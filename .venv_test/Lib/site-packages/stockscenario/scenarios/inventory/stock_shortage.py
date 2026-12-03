"""Inventory stock shortage disruption scenario."""

from __future__ import annotations

import random
import time
from typing import Any, ClassVar

from stockscenario.adapters.simpy_adapter import SimpyAdapter
from stockscenario.config import Settings
from stockscenario.core.events import ScenarioEvent
from stockscenario.core.results import ResultStatus, ScenarioResult
from stockscenario.models import InventoryState, ProductionOrder, QualityBatch, normalize_erp_state
from stockscenario.validation.rules import ValidationRules
from stockscenario.workflows.dependencies import WorkflowDependencies


class StockShortageScenario:
    """Simulates sudden stockouts on selected inventory items and cross-module cascades."""

    name: str = "stock_shortage"
    description: str = (
        "Simulates sudden stockouts across inventory SKUs and traces cascades "
        "to halted production orders and emergency substitute quality risk."
    )
    module: str = "inventory"
    tags: ClassVar[list[str]] = ["inventory", "stockout", "shortage", "cascade"]

    def run(
        self,
        state: Any = None,
        config: Settings | None = None,
        **kwargs: Any,
    ) -> ScenarioResult:
        """Execute the stock shortage scenario simulation."""
        start_time = time.perf_counter()
        cfg = Settings(**config) if isinstance(config, dict) else (config or Settings())
        erp_state = normalize_erp_state(state, seed=cfg.random_seed)
        inv_state: InventoryState = erp_state["inventory"]
        production_orders: list[ProductionOrder] = erp_state["production_orders"]
        quality_batches: list[QualityBatch] = erp_state["quality_batches"]

        if not inv_state.items:
            raise ValueError("InventoryState must contain at least one item for stock_shortage.")

        rng = random.Random(cfg.random_seed)
        item_ids = list(inv_state.items.keys())
        requested_ids: list[str] | None = kwargs.get("affected_item_ids")
        if requested_ids:
            selected_ids = [iid for iid in requested_ids if iid in inv_state.items]
            if not selected_ids:
                raise ValueError(f"None of requested affected_item_ids found: {requested_ids}")
        else:
            count = int(kwargs.get("shortage_count", min(2, len(item_ids))))
            count = max(1, min(count, len(item_ids)))
            selected_ids = rng.sample(item_ids, k=count)

        emergency_premium_rate = float(kwargs.get("emergency_premium_rate", 0.35))
        lost_sales_margin = float(kwargs.get("lost_sales_margin", 0.25))

        events: list[ScenarioEvent] = []
        total_financial_impact = 0.0
        recovery_days_list: list[float] = []
        stopped_orders: list[str] = []
        risky_batches: list[str] = []

        def shortage_process(
            env: Any,
            timeline: list[dict[str, Any]],
            sim_state: dict[str, Any],
            sim_metrics: dict[str, Any],
            **_unused: Any,
        ) -> Any:
            nonlocal total_financial_impact
            step_init = 0.25 if cfg.simulation_days <= 2 else 1.0
            yield env.timeout(step_init)
            sim_metrics["ticks_processed"] += 1
            sim_metrics["disruptions_triggered"] += len(selected_ids)

            for iid in selected_ids:
                item = inv_state.items[iid]
                pre_qty = item.quantity_on_hand
                item.quantity_on_hand = 0.0
                rec_days = float(max(1, item.lead_time_days))
                recovery_days_list.append(rec_days)

                unfulfilled_units = max(item.demand_rate, 10.0) * min(rec_days, cfg.simulation_days)
                lost_sales_cost = unfulfilled_units * item.unit_cost * (1.0 + lost_sales_margin)
                emergency_order_cost = (
                    item.reorder_quantity * item.unit_cost * emergency_premium_rate
                )
                item_financial = round(lost_sales_cost + emergency_order_cost, 2)
                total_financial_impact += item_financial

                timeline.append(
                    {
                        "timestamp": float(env.now),
                        "event_type": "inventory_shortage",
                        "module": "inventory",
                        "item_id": iid,
                        "previous_qty": pre_qty,
                        "recovery_days": rec_days,
                    }
                )

                events.append(
                    ScenarioEvent(
                        event_type="inventory_shortage",
                        module="inventory",
                        severity="critical",
                        timestamp=float(env.now),
                        affected_items=[iid],
                        impact_data={
                            "sku": item.sku,
                            "previous_quantity": pre_qty,
                            "unfulfilled_units": round(unfulfilled_units, 2),
                            "financial_impact": item_financial,
                            "recovery_days": rec_days,
                        },
                        cascades_to=WorkflowDependencies.get_affected_modules("inventory")
                        if cfg.enable_cross_module_impact
                        else [],
                        description=f"Complete stockout of {item.name} ({item.sku}); emergency reorder initiated.",
                    )
                )

            # Cascade to production & quality
            if cfg.enable_cross_module_impact:
                yield env.timeout(step_init)
                sim_metrics["ticks_processed"] += 1
                for order in production_orders:
                    missing = [iid for iid in selected_ids if iid in order.input_materials]
                    if missing:
                        order.status = "delayed"
                        order.end_date += max(recovery_days_list, default=3.0)
                        stopped_orders.append(order.order_id)

                if stopped_orders:
                    events.append(
                        ScenarioEvent(
                            event_type="production_halt_due_to_shortage",
                            module="production",
                            severity="high",
                            timestamp=float(env.now),
                            affected_items=list(stopped_orders),
                            impact_data={
                                "missing_materials": list(selected_ids),
                                "halted_orders": len(stopped_orders),
                            },
                            cascades_to=["quality"],
                            description=f"{len(stopped_orders)} production order(s) halted due to component stockout.",
                        )
                    )

                for batch in quality_batches:
                    if batch.product_id in selected_ids:
                        batch.status = "quarantined"
                        batch.failure_reasons.append(
                            "Expedited substitute material inspection hold"
                        )
                        risky_batches.append(batch.batch_id)

                if risky_batches:
                    events.append(
                        ScenarioEvent(
                            event_type="quality_substitute_hold",
                            module="quality",
                            severity="medium",
                            timestamp=float(env.now),
                            affected_items=list(risky_batches),
                            impact_data={"quarantined_batches": len(risky_batches)},
                            cascades_to=[],
                            description="Expedited replacement materials placed on incoming QC hold.",
                        )
                    )

            remaining = max(0, cfg.simulation_days - int(env.now))
            if remaining > 0:
                yield env.timeout(remaining)
                sim_metrics["ticks_processed"] += remaining

        adapter = SimpyAdapter()
        adapter.setup(cfg)
        adapter.run_simulation(
            self,
            erp_state,
            duration_days=cfg.simulation_days,
            process_factory=shortage_process,
        )

        violations = ValidationRules.validate_inventory(inv_state)
        for order in production_orders:
            violations.extend(ValidationRules.validate_production(order))

        recovery_days = round(max(recovery_days_list) if recovery_days_list else 0.0, 2)
        total_financial_impact = round(total_financial_impact, 2)

        recommendations = [
            f"Expedite emergency replenishment for {', '.join(selected_ids)} to recover within {recovery_days} days.",
            "Increase safety stock levels on single-sourced or high-demand SKUs.",
        ]
        if stopped_orders:
            recommendations.append(
                f"Re-sequence production orders ({', '.join(stopped_orders)}) until materials arrive."
            )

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
                "stockout_items_count": len(selected_ids),
                "total_financial_impact": total_financial_impact,
                "recovery_days": recovery_days,
                "affected_production_orders": len(stopped_orders),
                "affected_item_ids": selected_ids,
                "affected_order_ids": stopped_orders,
            },
            violations=violations,
            recommendations=recommendations,
            execution_time_ms=elapsed_ms,
            simulation_days=cfg.simulation_days,
        )
