"""Quality batch rejection disruption scenario."""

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


class BatchRejectionScenario:
    """Simulates quality inspection batch rejections, rework/scrap, and supply gaps."""

    name: str = "batch_rejection"
    description: str = (
        "Simulates rejection of N production quality batches, calculates rework "
        "and scrap losses, and traces downstream inventory supply gaps."
    )
    module: str = "quality"
    tags: ClassVar[list[str]] = ["quality", "rejection", "rework", "scrap"]

    def run(
        self,
        state: Any = None,
        config: Settings | None = None,
        **kwargs: Any,
    ) -> ScenarioResult:
        """Execute the batch rejection scenario simulation."""
        start_time = time.perf_counter()
        cfg = Settings(**config) if isinstance(config, dict) else (config or Settings())
        erp_state = normalize_erp_state(state, seed=cfg.random_seed)

        inv_state: InventoryState = erp_state["inventory"]
        batches: list[QualityBatch] = erp_state["quality_batches"]
        production_orders: list[ProductionOrder] = erp_state["production_orders"]
        if not batches:
            raise ValueError("At least one QualityBatch is required for batch_rejection.")

        defect_rate = float(kwargs.get("defect_rate", 0.12))
        if not (0.0 <= defect_rate <= 1.0):
            raise ValueError(f"defect_rate must be in [0, 1], got {defect_rate}")

        rework_ratio = float(kwargs.get("rework_ratio", 0.6))
        rework_ratio = max(0.0, min(1.0, rework_ratio))

        rng = random.Random(cfg.random_seed)
        requested_ids: list[str] | None = kwargs.get("batch_ids")
        if requested_ids:
            rejected_batches = [b for b in batches if b.batch_id in requested_ids]
            if not rejected_batches:
                raise ValueError(f"No matching batches found for {requested_ids}")
        else:
            count = int(kwargs.get("rejected_count", min(2, len(batches))))
            count = max(1, min(count, len(batches)))
            rejected_batches = rng.sample(batches, k=count)

        matched_product_ids = {
            b.product_id for b in rejected_batches if b.product_id in inv_state.items
        }
        usable_inventory_before = round(
            sum(inv_state.items[pid].quantity_on_hand for pid in matched_product_ids),
            2,
        )

        events: list[ScenarioEvent] = []
        rework_cost = 0.0
        scrap_value = 0.0
        supply_gap = 0.0
        violations: list[str] = []

        def rejection_process(
            env: Any,
            timeline: list[dict[str, Any]],
            sim_state: dict[str, Any],
            sim_metrics: dict[str, Any],
            **_unused: Any,
        ) -> Any:
            nonlocal rework_cost, scrap_value, supply_gap
            step_init = 0.25 if cfg.simulation_days <= 1 else 1.0
            yield env.timeout(step_init)
            sim_metrics["ticks_processed"] += 1

            for batch in rejected_batches:
                prev_status = batch.status
                batch.defect_quantity = round(batch.quantity * defect_rate, 2)
                batch.status = "failed"
                batch.failure_reasons.append(
                    f"Defect rate {batch.defect_rate:.2%} exceeded 5.00% QC tolerance"
                )

                # Look up unit cost from inventory if product matches an item, else nominal $60
                item = inv_state.items.get(batch.product_id)
                unit_cost = item.unit_cost if item is not None else 60.0

                rework_units = round(batch.quantity * rework_ratio, 2)
                scrap_units = round(batch.quantity - rework_units, 2)
                b_rework_cost = round(rework_units * unit_cost * 0.35, 2)
                b_scrap_val = round(scrap_units * unit_cost, 2)

                rework_cost += b_rework_cost
                scrap_value += b_scrap_val
                supply_gap += scrap_units

                if item is not None:
                    item.quantity_on_hand = max(0.0, round(item.quantity_on_hand - scrap_units, 2))

                violations.extend(
                    ValidationRules.validate_quality(batch, previous_status=prev_status)
                )
                sim_metrics["disruptions_triggered"] += 1
                timeline.append(
                    {
                        "timestamp": float(env.now),
                        "event_type": "batch_rejected",
                        "module": "quality",
                        "batch_id": batch.batch_id,
                        "defect_rate": batch.defect_rate,
                        "scrap_units": scrap_units,
                    }
                )

            usable_after_now = round(
                sum(inv_state.items[pid].quantity_on_hand for pid in matched_product_ids),
                2,
            )

            events.append(
                ScenarioEvent(
                    event_type="quality_batch_rejection",
                    module="quality",
                    severity="critical"
                    if defect_rate >= 0.10 or len(rejected_batches) >= 2
                    else "high",
                    timestamp=float(env.now),
                    affected_items=[b.batch_id for b in rejected_batches],
                    impact_data={
                        "rejected_batches": len(rejected_batches),
                        "rework_cost": round(rework_cost, 2),
                        "scrap_value": round(scrap_value, 2),
                        "supply_gap": round(supply_gap, 2),
                    },
                    cascades_to=WorkflowDependencies.get_affected_modules("quality")
                    if cfg.enable_cross_module_impact
                    else [],
                    description=(
                        f"Rejected {len(rejected_batches)} batch(es) at {defect_rate:.1%} defect rate; "
                        f"supply gap {supply_gap:.1f} units."
                    ),
                )
            )

            if cfg.enable_cross_module_impact and supply_gap > 0:
                events.append(
                    ScenarioEvent(
                        event_type="inventory_shortfall_from_scrap",
                        module="inventory",
                        severity="high",
                        timestamp=float(env.now),
                        affected_items=[b.product_id for b in rejected_batches],
                        impact_data={
                            "supply_gap_units": round(supply_gap, 2),
                            "usable_inventory_before": usable_inventory_before,
                            "usable_inventory_after": usable_after_now,
                        },
                        cascades_to=["production"],
                        description=f"Scrapped output created a {supply_gap:.1f}-unit supply shortfall.",
                    )
                )

                impacted_orders: list[str] = []
                for p_order in production_orders:
                    for mat_id, needed_qty in p_order.input_materials.items():
                        if (
                            mat_id in matched_product_ids
                            and inv_state.items[mat_id].quantity_on_hand < needed_qty
                        ):
                            p_order.status = "delayed"
                            p_order.end_date += 2.0
                            impacted_orders.append(p_order.order_id)
                            break

                if impacted_orders:
                    events.append(
                        ScenarioEvent(
                            event_type="production_impact_from_quality_rejection",
                            module="production",
                            severity="high",
                            timestamp=float(env.now),
                            affected_items=impacted_orders,
                            impact_data={"delayed_orders": len(impacted_orders)},
                            cascades_to=[],
                            description=f"{len(impacted_orders)} production order(s) delayed due to quality scrap shortfall.",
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
            process_factory=rejection_process,
        )

        violations.extend(ValidationRules.validate_inventory(inv_state))
        rework_cost = round(rework_cost, 2)
        scrap_value = round(scrap_value, 2)
        supply_gap = round(supply_gap, 2)
        usable_inventory_after = round(
            sum(inv_state.items[pid].quantity_on_hand for pid in matched_product_ids),
            2,
        )
        inventory_reduction_units = round(usable_inventory_before - usable_inventory_after, 2)

        recommendations = [
            "Perform root-cause CAPA audit on tooling calibration and raw material lot quality.",
            f"Schedule makeup production run to cover {supply_gap:.1f} scrapped unit(s).",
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
                "rejected_batches": len(rejected_batches),
                "rework_cost": rework_cost,
                "scrap_value": scrap_value,
                "supply_gap": supply_gap,
                "usable_inventory_before": usable_inventory_before,
                "usable_inventory_after": usable_inventory_after,
                "inventory_reduction_units": inventory_reduction_units,
                "total_financial_impact": round(rework_cost + scrap_value, 2),
            },
            violations=violations,
            recommendations=recommendations,
            execution_time_ms=elapsed_ms,
            simulation_days=cfg.simulation_days,
        )
