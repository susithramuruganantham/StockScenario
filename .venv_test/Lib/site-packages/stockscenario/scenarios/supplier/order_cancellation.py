"""Supplier order cancellation disruption scenario."""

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


class OrderCancellationScenario:
    """Simulates abrupt supplier order cancellations and alternative sourcing evaluation."""

    name: str = "order_cancellation"
    description: str = (
        "Simulates supplier purchase order cancellation, identifies backup "
        "suppliers, and quantifies sourcing gaps and cost premiums."
    )
    module: str = "supplier"
    tags: ClassVar[list[str]] = ["supplier", "cancellation", "sourcing", "procurement"]

    def run(
        self,
        state: Any = None,
        config: Settings | None = None,
        **kwargs: Any,
    ) -> ScenarioResult:
        """Execute the order cancellation scenario simulation."""
        start_time = time.perf_counter()
        cfg = Settings(**config) if isinstance(config, dict) else (config or Settings())
        erp_state = normalize_erp_state(state, seed=cfg.random_seed)

        inv_state: InventoryState = erp_state["inventory"]
        suppliers: list[Supplier] = erp_state["suppliers"]
        production_orders: list[ProductionOrder] = erp_state["production_orders"]

        if not suppliers:
            raise ValueError("At least one Supplier is required for order_cancellation.")

        cancel_all = bool(kwargs.get("cancel_all", False))
        supplier_id: str | None = kwargs.get("supplier_id")

        if cancel_all:
            cancelled_suppliers = list(suppliers)
        elif supplier_id:
            cancelled_suppliers = [s for s in suppliers if s.supplier_id == supplier_id]
            if not cancelled_suppliers:
                raise ValueError(f"Supplier '{supplier_id}' not found in state.")
        else:
            # Default: pick supplier with active orders (or lowest reliability with active orders)
            with_orders = [s for s in suppliers if s.active_orders]
            cancelled_suppliers = [with_orders[0]] if with_orders else [suppliers[0]]

        cancelled_ids = {s.supplier_id for s in cancelled_suppliers}
        backup_pool = [
            s
            for s in suppliers
            if s.supplier_id not in cancelled_ids and s.reliability_score >= 0.6
        ]

        events: list[ScenarioEvent] = []
        cancelled_orders_count = 0
        sourcing_gap_units = 0.0
        cost_premium = 0.0
        alternatives_matched = 0
        affected_items: list[str] = []

        def cancellation_process(
            env: Any,
            timeline: list[dict[str, Any]],
            sim_state: dict[str, Any],
            sim_metrics: dict[str, Any],
            **_unused: Any,
        ) -> Any:
            nonlocal cancelled_orders_count, sourcing_gap_units, cost_premium, alternatives_matched
            step_init = 0.25 if cfg.simulation_days <= 1 else 1.0
            yield env.timeout(step_init)
            sim_metrics["ticks_processed"] += 1

            for sup in cancelled_suppliers:
                orders_to_cancel = list(sup.active_orders)
                if not orders_to_cancel:
                    # Synthesize a nominal pending PO if supplier has none explicitly listed
                    orders_to_cancel = [
                        {
                            "order_id": f"PO-{sup.supplier_id}-AUTO",
                            "item_id": next(iter(inv_state.items.keys()), "ITEM-001"),
                            "quantity": max(sup.min_order_quantity, 50.0),
                            "unit_cost": 50.0,
                        }
                    ]

                sup.active_orders = []
                sup.disruption_history.append(
                    {
                        "day": float(env.now),
                        "type": "order_cancellation",
                        "count": len(orders_to_cancel),
                    }
                )

                for order in orders_to_cancel:
                    cancelled_orders_count += 1
                    qty = float(order.get("quantity", 50.0))
                    unit_cost = float(order.get("unit_cost", 50.0))
                    item_id = str(order.get("item_id", ""))
                    if item_id and item_id not in affected_items:
                        affected_items.append(item_id)

                    # Find backup supplier linked to the item or any reliable backup
                    item_obj = inv_state.items.get(item_id)
                    alt_supplier: Supplier | None = None
                    if item_obj is not None:
                        for b_sup in backup_pool:
                            if b_sup.supplier_id in item_obj.supplier_ids:
                                alt_supplier = b_sup
                                break
                    if alt_supplier is None and backup_pool:
                        alt_supplier = max(backup_pool, key=lambda s: s.reliability_score)

                    if alt_supplier is not None:
                        alternatives_matched += 1
                        # Spot-buy cost premium 18% and 20% temporary transition gap
                        cost_premium += qty * unit_cost * 0.18
                        sourcing_gap_units += qty * 0.20
                    else:
                        # Uncovered gap + emergency spot market premium 45%
                        sourcing_gap_units += qty
                        cost_premium += qty * unit_cost * 0.45

                sim_metrics["disruptions_triggered"] += 1
                timeline.append(
                    {
                        "timestamp": float(env.now),
                        "event_type": "supplier_order_cancelled",
                        "module": "supplier",
                        "supplier_id": sup.supplier_id,
                        "cancelled_orders": len(orders_to_cancel),
                    }
                )

                events.append(
                    ScenarioEvent(
                        event_type="supplier_order_cancelled",
                        module="supplier",
                        severity="critical" if not backup_pool else "high",
                        timestamp=float(env.now),
                        affected_items=list(affected_items),
                        impact_data={
                            "supplier_id": sup.supplier_id,
                            "cancelled_orders": len(orders_to_cancel),
                            "alternative_available": bool(backup_pool),
                        },
                        cascades_to=WorkflowDependencies.get_affected_modules("supplier")
                        if cfg.enable_cross_module_impact
                        else [],
                        description=f"Supplier {sup.name} cancelled {len(orders_to_cancel)} open purchase order(s).",
                    )
                )

            if cfg.enable_cross_module_impact and sourcing_gap_units > 0 and affected_items:
                events.append(
                    ScenarioEvent(
                        event_type="inventory_sourcing_gap",
                        module="inventory",
                        severity="high" if backup_pool else "critical",
                        timestamp=float(env.now),
                        affected_items=list(affected_items),
                        impact_data={"sourcing_gap_units": round(sourcing_gap_units, 2)},
                        cascades_to=["production"],
                        description=f"Cancelled supplier orders left {sourcing_gap_units:.1f} unit sourcing gap.",
                    )
                )
                impacted_orders = [
                    o.order_id
                    for o in production_orders
                    if any(iid in o.input_materials for iid in affected_items)
                ]
                for o in production_orders:
                    if o.order_id in impacted_orders:
                        o.status = "delayed"
                        o.end_date += 4.0
                if impacted_orders:
                    events.append(
                        ScenarioEvent(
                            event_type="production_rescheduled_due_to_cancellation",
                            module="production",
                            severity="high",
                            timestamp=float(env.now),
                            affected_items=impacted_orders,
                            impact_data={"delayed_orders": len(impacted_orders)},
                            cascades_to=[],
                            description=f"{len(impacted_orders)} production order(s) delayed awaiting replacement sourcing.",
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
            process_factory=cancellation_process,
        )

        alternative_found = alternatives_matched > 0 and len(backup_pool) > 0
        sourcing_gap_units = round(sourcing_gap_units, 2)
        cost_premium = round(cost_premium, 2)

        violations: list[str] = []
        for sup in suppliers:
            violations.extend(ValidationRules.validate_supplier(sup))

        recommendations = [
            "Maintain dual-sourcing agreements for all critical BOM components."
            if alternative_found
            else "URGENT: Qualify secondary suppliers immediately; zero backup vendors available.",
            f"Negotiate spot-buy framework contracts to cap emergency cost premiums ({cost_premium:,.2f}).",
        ]

        has_critical = any(e.severity == "critical" for e in events)
        status: ResultStatus = (
            "failure" if (violations or has_critical or not alternative_found) else "warning"
        )
        elapsed_ms = round((time.perf_counter() - start_time) * 1000.0, 3)

        return ScenarioResult(
            scenario_name=self.name,
            module=self.module,
            status=status,
            events=events,
            metrics={
                "cancelled_orders": cancelled_orders_count,
                "sourcing_gap_units": sourcing_gap_units,
                "alternative_found": alternative_found,
                "cost_premium": cost_premium,
                "affected_items": affected_items,
            },
            violations=violations,
            recommendations=recommendations,
            execution_time_ms=elapsed_ms,
            simulation_days=cfg.simulation_days,
        )
