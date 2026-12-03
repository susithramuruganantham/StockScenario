"""Inventory demand spike disruption scenario."""

from __future__ import annotations

import time
from typing import Any, ClassVar

from stockscenario.adapters.simpy_adapter import SimpyAdapter
from stockscenario.config import Settings
from stockscenario.core.events import ScenarioEvent
from stockscenario.core.results import ResultStatus, ScenarioResult
from stockscenario.models import InventoryState, ProductionOrder, normalize_erp_state
from stockscenario.validation.rules import ValidationRules
from stockscenario.workflows.dependencies import WorkflowDependencies


class DemandSpikeScenario:
    """Simulates a sudden surge in demand (1.5x-5x) and resulting stock depletion."""

    name: str = "demand_spike"
    description: str = (
        "Simulates an unexpected customer demand surge (1.5x-5x), recalculating "
        "inventory depletion timelines and emergency replenishment costs."
    )
    module: str = "inventory"
    tags: ClassVar[list[str]] = ["inventory", "demand", "spike", "replenishment"]

    def run(
        self,
        state: Any = None,
        config: Settings | None = None,
        **kwargs: Any,
    ) -> ScenarioResult:
        """Execute the demand spike scenario simulation."""
        start_time = time.perf_counter()
        cfg = Settings(**config) if isinstance(config, dict) else (config or Settings())
        erp_state = normalize_erp_state(state, seed=cfg.random_seed)
        inv_state: InventoryState = erp_state["inventory"]
        production_orders: list[ProductionOrder] = erp_state["production_orders"]

        if not inv_state.items:
            raise ValueError("InventoryState must contain at least one item for demand_spike.")

        spike_multiplier = float(kwargs.get("spike_multiplier", 2.5))
        if spike_multiplier <= 0:
            raise ValueError(f"spike_multiplier must be > 0, got {spike_multiplier}")

        target_items: list[str] | None = kwargs.get("target_items")
        active_items = (
            {k: v for k, v in inv_state.items.items() if k in target_items}
            if target_items
            else dict(inv_state.items)
        )
        if not active_items:
            raise ValueError("No matching items found for demand_spike.")

        events: list[ScenarioEvent] = []
        emergency_orders = 0
        total_additional_cost = 0.0
        stockout_days_map: dict[str, float] = {}
        triggered_reorders: set[str] = set()
        stocked_out_items: set[str] = set()

        def spike_process(
            env: Any,
            timeline: list[dict[str, Any]],
            sim_state: dict[str, Any],
            sim_metrics: dict[str, Any],
            **_unused: Any,
        ) -> Any:
            nonlocal emergency_orders, total_additional_cost
            sim_metrics["disruptions_triggered"] += 1

            for day in range(1, cfg.simulation_days + 1):
                sim_metrics["ticks_processed"] += 1

                for iid, item in active_items.items():
                    spiked_demand = max(item.demand_rate, 1.0) * spike_multiplier
                    item.quantity_on_hand = max(0.0, item.quantity_on_hand - spiked_demand)

                    if item.is_below_reorder_point and iid not in triggered_reorders:
                        triggered_reorders.add(iid)
                        emergency_orders += 1
                        expedite_fee = round(item.reorder_quantity * item.unit_cost * 0.2, 2)
                        total_additional_cost += expedite_fee
                        timeline.append(
                            {
                                "timestamp": float(day),
                                "event_type": "emergency_reorder_triggered",
                                "module": "inventory",
                                "item_id": iid,
                                "cost": expedite_fee,
                            }
                        )
                        events.append(
                            ScenarioEvent(
                                event_type="emergency_reorder_triggered",
                                module="inventory",
                                severity="high" if spike_multiplier >= 3.0 else "medium",
                                timestamp=float(day),
                                affected_items=[iid],
                                impact_data={
                                    "remaining_qty": round(item.quantity_on_hand, 2),
                                    "reorder_point": item.reorder_point,
                                    "expedite_cost": expedite_fee,
                                },
                                cascades_to=WorkflowDependencies.get_affected_modules("inventory")
                                if cfg.enable_cross_module_impact
                                else [],
                                description=f"Demand spike ({spike_multiplier}x) pushed {item.name} below ROP.",
                            )
                        )

                    if item.quantity_on_hand <= 0 and iid not in stocked_out_items:
                        stocked_out_items.add(iid)
                        stockout_days_map[iid] = float(day)
                        lost_margin = round(spiked_demand * item.unit_cost * 0.3, 2)
                        total_additional_cost += lost_margin
                        events.append(
                            ScenarioEvent(
                                event_type="demand_spike_stockout",
                                module="inventory",
                                severity="critical",
                                timestamp=float(day),
                                affected_items=[iid],
                                impact_data={
                                    "day_of_stockout": day,
                                    "spike_multiplier": spike_multiplier,
                                    "daily_shortfall": round(spiked_demand, 2),
                                },
                                cascades_to=WorkflowDependencies.get_affected_modules("inventory")
                                if cfg.enable_cross_module_impact
                                else [],
                                description=f"{item.name} depleted to zero on day {day} under {spike_multiplier}x demand.",
                            )
                        )
                if day < cfg.simulation_days:
                    yield env.timeout(1)

            if cfg.enable_cross_module_impact and stocked_out_items:
                delayed_orders: list[str] = []
                for p_order in production_orders:
                    if any(mat_id in stocked_out_items for mat_id in p_order.input_materials):
                        p_order.status = "delayed"
                        p_order.end_date += 3.0
                        delayed_orders.append(p_order.order_id)
                if delayed_orders:
                    events.append(
                        ScenarioEvent(
                            event_type="production_delay_from_demand_spike",
                            module="production",
                            severity="high",
                            timestamp=float(max(stockout_days_map.values())),
                            affected_items=delayed_orders,
                            impact_data={"delayed_orders": len(delayed_orders)},
                            cascades_to=["quality"],
                            description=f"{len(delayed_orders)} production order(s) delayed by demand-driven stockouts.",
                        )
                    )

                risky_batches = [
                    b.batch_id
                    for b in erp_state["quality_batches"]
                    if b.product_id in stocked_out_items
                ]
                if risky_batches:
                    events.append(
                        ScenarioEvent(
                            event_type="quality_expedite_risk",
                            module="quality",
                            severity="medium",
                            timestamp=float(max(stockout_days_map.values())),
                            affected_items=risky_batches,
                            impact_data={"expedited_batches": len(risky_batches)},
                            cascades_to=[],
                            description="Expedited replenishment batches flagged for priority incoming QC.",
                        )
                    )

            yield env.timeout(1)

        adapter = SimpyAdapter()
        adapter.setup(cfg)
        adapter.run_simulation(
            self,
            erp_state,
            duration_days=cfg.simulation_days,
            process_factory=spike_process,
        )

        # Estimate earliest days until stockout across active items
        if stockout_days_map:
            days_until_stockout = min(stockout_days_map.values())
        else:
            projected = [
                round(item.quantity_on_hand / max(item.demand_rate * spike_multiplier, 0.1), 2)
                for item in active_items.values()
            ]
            days_until_stockout = min(projected) if projected else float(cfg.simulation_days)

        violations = ValidationRules.validate_inventory(inv_state)
        total_additional_cost = round(total_additional_cost, 2)

        recommendations = [
            f"Pre-authorize expedited supplier POs for {emergency_orders} depleted SKU(s).",
            f"Adjust safety stock thresholds dynamically when demand exceeds {spike_multiplier:.1f}x baseline.",
        ]

        has_critical = any(e.severity == "critical" for e in events)
        status: ResultStatus = (
            "failure" if (violations or has_critical) else ("warning" if events else "success")
        )
        elapsed_ms = round((time.perf_counter() - start_time) * 1000.0, 3)

        return ScenarioResult(
            scenario_name=self.name,
            module=self.module,
            status=status,
            events=events,
            metrics={
                "spike_multiplier": spike_multiplier,
                "days_until_stockout": round(days_until_stockout, 2),
                "emergency_orders_triggered": emergency_orders,
                "total_additional_cost": total_additional_cost,
                "stocked_out_items": len(stocked_out_items),
            },
            violations=violations,
            recommendations=recommendations,
            execution_time_ms=elapsed_ms,
            simulation_days=cfg.simulation_days,
        )
