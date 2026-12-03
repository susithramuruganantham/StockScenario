"""Supplier delivery delay disruption scenario."""

from __future__ import annotations

import time
from typing import Any, ClassVar

from stockscenario.adapters.simpy_adapter import SimpyAdapter
from stockscenario.config import Settings
from stockscenario.core.events import ScenarioEvent
from stockscenario.core.results import ResultStatus, ScenarioResult
from stockscenario.models import InventoryState, ProductionOrder, Supplier, normalize_erp_state
from stockscenario.validation.rules import ValidationRules
from stockscenario.workflows.dependencies import WorkflowDependencies


class DeliveryDelayScenario:
    """Simulates inbound supplier shipment delays and downstream inventory/production impact."""

    name: str = "delivery_delay"
    description: str = (
        "Simulates a supplier shipment delay of N days and evaluates resulting "
        "inventory depletion, production schedule slips, and financial penalties."
    )
    module: str = "supplier"
    tags: ClassVar[list[str]] = ["supplier", "delay", "lead-time", "logistics"]

    def run(
        self,
        state: Any = None,
        config: Settings | None = None,
        **kwargs: Any,
    ) -> ScenarioResult:
        """Execute the supplier delivery delay scenario simulation."""
        start_time = time.perf_counter()
        cfg = Settings(**config) if isinstance(config, dict) else (config or Settings())
        erp_state = normalize_erp_state(state, seed=cfg.random_seed)

        inv_state: InventoryState = erp_state["inventory"]
        suppliers: list[Supplier] = erp_state["suppliers"]
        production_orders: list[ProductionOrder] = erp_state["production_orders"]

        if not suppliers:
            raise ValueError("At least one Supplier is required for delivery_delay.")

        delay_days = int(kwargs.get("delay_days", 7))
        if delay_days < 0:
            raise ValueError(f"delay_days must be >= 0, got {delay_days}")

        target_supplier_id: str | None = kwargs.get("supplier_id")
        if target_supplier_id:
            target_suppliers = [s for s in suppliers if s.supplier_id == target_supplier_id]
            if not target_suppliers:
                raise ValueError(f"Supplier '{target_supplier_id}' not found in state.")
        else:
            target_suppliers = [suppliers[0]]

        events: list[ScenarioEvent] = []
        affected_item_ids: list[str] = []
        affected_order_ids: list[str] = []
        financial_impact = 0.0
        inventory_units_depleted = 0.0
        rop_breached_items: list[str] = []
        stockout_item_ids: list[str] = []

        def delay_process(
            env: Any,
            timeline: list[dict[str, Any]],
            sim_state: dict[str, Any],
            sim_metrics: dict[str, Any],
            **_unused: Any,
        ) -> Any:
            nonlocal financial_impact, inventory_units_depleted
            step_init = 0.25 if cfg.simulation_days <= 1 else 1.0
            yield env.timeout(step_init)
            sim_metrics["ticks_processed"] += 1

            for sup in target_suppliers:
                sup.disruption_history.append(
                    {"day": float(env.now), "type": "delivery_delay", "delay_days": delay_days}
                )
                for order in sup.active_orders:
                    item_id = str(order.get("item_id", ""))
                    if item_id and item_id in inv_state.items and item_id not in affected_item_ids:
                        affected_item_ids.append(item_id)
                    order["expected_day"] = (
                        float(order.get("expected_day", sup.avg_lead_time_days)) + delay_days
                    )

                # Also match items linked to supplier_ids
                for iid, item in inv_state.items.items():
                    if sup.supplier_id in item.supplier_ids and iid not in affected_item_ids:
                        affected_item_ids.append(iid)

                sim_metrics["disruptions_triggered"] += 1
                timeline.append(
                    {
                        "timestamp": float(env.now),
                        "event_type": "supplier_delivery_delayed",
                        "module": "supplier",
                        "supplier_id": sup.supplier_id,
                        "delay_days": delay_days,
                    }
                )
                events.append(
                    ScenarioEvent(
                        event_type="supplier_delivery_delayed",
                        module="supplier",
                        severity="critical"
                        if delay_days >= 7
                        else ("high" if delay_days >= 3 else "medium"),
                        timestamp=float(env.now),
                        affected_items=list(affected_item_ids),
                        impact_data={
                            "supplier_id": sup.supplier_id,
                            "supplier_name": sup.name,
                            "delay_days": delay_days,
                            "delayed_orders": len(sup.active_orders),
                        },
                        cascades_to=WorkflowDependencies.get_affected_modules("supplier")
                        if cfg.enable_cross_module_impact
                        else [],
                        description=f"Supplier {sup.name} shipment delayed by {delay_days} day(s).",
                    )
                )

            # Simulate inventory drawdown across the delay window
            sim_window = min(cfg.simulation_days, max(0, delay_days))
            for _ in range(sim_window):
                sim_metrics["ticks_processed"] += 1
                for iid in affected_item_ids:
                    item = inv_state.items[iid]
                    before_qty = item.quantity_on_hand
                    shortfall = max(0.0, item.demand_rate - before_qty)
                    item.quantity_on_hand = max(0.0, before_qty - item.demand_rate)
                    inventory_units_depleted += before_qty - item.quantity_on_hand
                    if shortfall > 0:
                        financial_impact += shortfall * item.unit_cost * 1.25
                    if item.is_below_reorder_point and iid not in rop_breached_items:
                        rop_breached_items.append(iid)
                    if item.quantity_on_hand <= 0 and iid not in stockout_item_ids:
                        stockout_item_ids.append(iid)
                if env.now + 1 < cfg.simulation_days:
                    yield env.timeout(1)

            # Expedited shipping penalty + inventory/production cascades
            for iid in affected_item_ids:
                item = inv_state.items[iid]
                financial_impact += (
                    item.reorder_quantity * item.unit_cost * 0.05 * (delay_days / 7.0)
                )

            if cfg.enable_cross_module_impact:
                if rop_breached_items or stockout_item_ids:
                    impacted_inv = list(dict.fromkeys(rop_breached_items + stockout_item_ids))
                    events.append(
                        ScenarioEvent(
                            event_type="inventory_depletion_during_delay",
                            module="inventory",
                            severity="critical" if stockout_item_ids else "high",
                            timestamp=float(env.now),
                            affected_items=impacted_inv,
                            impact_data={
                                "units_depleted": round(inventory_units_depleted, 2),
                                "rop_breaches": len(rop_breached_items),
                                "stockouts": len(stockout_item_ids),
                            },
                            cascades_to=["production"],
                            description=(
                                f"Delayed supply depleted {inventory_units_depleted:.1f} units; "
                                f"{len(stockout_item_ids)} stockout(s), {len(rop_breached_items)} ROP breach(es)."
                            ),
                        )
                    )

                for p_order in production_orders:
                    if delay_days > 0 and any(
                        iid in p_order.input_materials for iid in affected_item_ids
                    ):
                        p_order.status = "delayed"
                        p_order.end_date += float(delay_days)
                        affected_order_ids.append(p_order.order_id)

                if affected_order_ids:
                    events.append(
                        ScenarioEvent(
                            event_type="production_schedule_slip",
                            module="production",
                            severity="high" if delay_days >= 5 else "medium",
                            timestamp=float(env.now),
                            affected_items=list(affected_order_ids),
                            impact_data={
                                "production_impact_days": delay_days,
                                "delayed_orders": len(affected_order_ids),
                            },
                            cascades_to=["quality", "inventory"],
                            description=f"{len(affected_order_ids)} production order(s) delayed by {delay_days} days.",
                        )
                    )

            remaining = max(0.0, float(cfg.simulation_days) - float(env.now))
            if remaining > 0:
                yield env.timeout(remaining)

        adapter = SimpyAdapter()
        adapter.setup(cfg)
        adapter.run_simulation(
            self,
            erp_state,
            duration_days=cfg.simulation_days,
            process_factory=delay_process,
        )

        violations: list[str] = []
        for sup in target_suppliers:
            violations.extend(ValidationRules.validate_supplier(sup))
        violations.extend(ValidationRules.validate_inventory(inv_state))
        for p_order in production_orders:
            violations.extend(ValidationRules.validate_production(p_order))

        production_impact_days = float(delay_days) if affected_order_ids else 0.0
        financial_impact = round(financial_impact, 2)
        remaining_inventory_total = round(
            sum(inv_state.items[iid].quantity_on_hand for iid in affected_item_ids),
            2,
        )

        recommendations = [
            f"Shift partial allocation from {target_suppliers[0].supplier_id} to backup qualified vendors.",
            "Trigger air-freight expediting for items dropping below safety stock.",
        ]

        has_critical = any(e.severity == "critical" for e in events)
        status: ResultStatus = (
            "failure"
            if (violations or has_critical)
            else ("warning" if delay_days > 0 else "success")
        )
        elapsed_ms = round((time.perf_counter() - start_time) * 1000.0, 3)

        return ScenarioResult(
            scenario_name=self.name,
            module=self.module,
            status=status,
            events=events,
            metrics={
                "delay_days": delay_days,
                "affected_items": len(affected_item_ids),
                "production_impact_days": production_impact_days,
                "financial_impact": financial_impact,
                "inventory_units_depleted": round(inventory_units_depleted, 2),
                "inventory_stockouts_caused": len(stockout_item_ids),
                "remaining_inventory_total": remaining_inventory_total,
                "affected_item_ids": affected_item_ids,
                "affected_order_ids": affected_order_ids,
            },
            violations=violations,
            recommendations=recommendations,
            execution_time_ms=elapsed_ms,
            simulation_days=cfg.simulation_days,
        )
