"""Quality damaged goods disruption scenario."""

from __future__ import annotations

import time
from typing import Any, ClassVar

from stockscenario.adapters.simpy_adapter import SimpyAdapter
from stockscenario.config import Settings
from stockscenario.core.events import ScenarioEvent
from stockscenario.core.results import ResultStatus, ScenarioResult
from stockscenario.models import InventoryState, ProductionOrder, QualityBatch, normalize_erp_state
from stockscenario.validation.rules import ValidationRules
from stockscenario.workflows.dependencies import WorkflowDependencies


class DamagedGoodsScenario:
    """Simulates warehouse or transit damage across inventory lots and quality holds."""

    name: str = "damaged_goods"
    description: str = (
        "Marks a percentage of on-hand inventory as damaged, places affected "
        "lots under quarantine hold, and computes supplier claim value."
    )
    module: str = "quality"
    tags: ClassVar[list[str]] = ["quality", "damage", "quarantine", "claims"]

    def run(
        self,
        state: Any = None,
        config: Settings | None = None,
        **kwargs: Any,
    ) -> ScenarioResult:
        """Execute the damaged goods scenario simulation."""
        start_time = time.perf_counter()
        cfg = Settings(**config) if isinstance(config, dict) else (config or Settings())
        erp_state = normalize_erp_state(state, seed=cfg.random_seed)

        inv_state: InventoryState = erp_state["inventory"]
        quality_batches: list[QualityBatch] = erp_state["quality_batches"]
        production_orders: list[ProductionOrder] = erp_state["production_orders"]

        if not inv_state.items:
            raise ValueError("InventoryState must contain at least one item for damaged_goods.")

        damage_percent = float(kwargs.get("damage_percent", 15.0))
        if not (0.0 <= damage_percent <= 100.0):
            raise ValueError(f"damage_percent must be in [0, 100], got {damage_percent}")

        quarantine_days = int(kwargs.get("quarantine_days", 5))
        if quarantine_days < 0:
            raise ValueError(f"quarantine_days must be >= 0, got {quarantine_days}")

        target_items: list[str] | None = kwargs.get("target_items")
        selected_items = (
            [inv_state.items[iid] for iid in target_items if iid in inv_state.items]
            if target_items
            else list(inv_state.items.values())[:3]
        )
        if not selected_items:
            raise ValueError("No matching inventory items found for damaged_goods.")

        usable_inventory_before = round(sum(i.quantity_on_hand for i in selected_items), 2)
        events: list[ScenarioEvent] = []
        damaged_units = 0.0
        claim_value = 0.0
        created_batches: list[QualityBatch] = []
        rop_breached_items: list[str] = []

        def damage_process(
            env: Any,
            timeline: list[dict[str, Any]],
            sim_state: dict[str, Any],
            sim_metrics: dict[str, Any],
            **_unused: Any,
        ) -> Any:
            nonlocal damaged_units, claim_value
            step_init = 0.25 if cfg.simulation_days <= 1 else 1.0
            yield env.timeout(step_init)
            sim_metrics["ticks_processed"] += 1

            for idx, item in enumerate(selected_items, start=1):
                dmg_qty = round(item.quantity_on_hand * (damage_percent / 100.0), 2)
                item.quantity_on_hand = max(0.0, round(item.quantity_on_hand - dmg_qty, 2))
                damaged_units += dmg_qty
                item_claim = round(dmg_qty * item.unit_cost, 2)
                claim_value += item_claim

                batch = QualityBatch(
                    batch_id=f"QB-DMG-{idx:03d}",
                    product_id=item.item_id,
                    quantity=max(dmg_qty, 1.0),
                    defect_quantity=dmg_qty,
                    inspection_date=float(env.now),
                    inspector_id="QC-DMG",
                    status="quarantined",
                    failure_reasons=["Physical transit/storage damage detected"],
                )
                created_batches.append(batch)
                quality_batches.append(batch)

                if item.is_below_reorder_point:
                    rop_breached_items.append(item.item_id)

                sim_metrics["disruptions_triggered"] += 1
                timeline.append(
                    {
                        "timestamp": float(env.now),
                        "event_type": "damaged_goods_quarantined",
                        "module": "quality",
                        "item_id": item.item_id,
                        "damaged_units": dmg_qty,
                        "claim_value": item_claim,
                    }
                )

            events.append(
                ScenarioEvent(
                    event_type="damaged_goods_hold",
                    module="quality",
                    severity="critical"
                    if damage_percent >= 25.0
                    else ("high" if damage_percent >= 10.0 else "medium"),
                    timestamp=float(env.now),
                    affected_items=[item.item_id for item in selected_items],
                    impact_data={
                        "damaged_units": round(damaged_units, 2),
                        "damage_percent": damage_percent,
                        "claim_value": round(claim_value, 2),
                        "quarantine_days": quarantine_days,
                    },
                    cascades_to=WorkflowDependencies.get_affected_modules("quality")
                    if cfg.enable_cross_module_impact
                    else [],
                    description=(
                        f"{damage_percent:.1f}% inventory damaged ({damaged_units:.1f} units); "
                        f"quarantined for {quarantine_days} days with claim value {claim_value:,.2f}."
                    ),
                )
            )

            if cfg.enable_cross_module_impact and rop_breached_items:
                events.append(
                    ScenarioEvent(
                        event_type="inventory_reorder_triggered_by_damage",
                        module="inventory",
                        severity="high",
                        timestamp=float(env.now),
                        affected_items=list(rop_breached_items),
                        impact_data={"below_rop_count": len(rop_breached_items)},
                        cascades_to=["production"],
                        description=f"{len(rop_breached_items)} item(s) fell below reorder point after quarantine.",
                    )
                )

            if cfg.enable_cross_module_impact and damaged_units > 0:
                impacted_orders: list[str] = []
                for p_order in production_orders:
                    for mat_id, req_qty in p_order.input_materials.items():
                        if (
                            mat_id in inv_state.items
                            and inv_state.items[mat_id].quantity_on_hand < req_qty
                        ):
                            p_order.status = "delayed"
                            p_order.end_date += float(max(1, quarantine_days))
                            impacted_orders.append(p_order.order_id)
                            break
                if impacted_orders:
                    events.append(
                        ScenarioEvent(
                            event_type="production_material_shortfall_from_damage",
                            module="production",
                            severity="high",
                            timestamp=float(env.now),
                            affected_items=impacted_orders,
                            impact_data={"delayed_orders": len(impacted_orders)},
                            cascades_to=[],
                            description=f"{len(impacted_orders)} production order(s) delayed after quality quarantine.",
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
            process_factory=damage_process,
        )

        violations = ValidationRules.validate_inventory(inv_state)
        for batch in created_batches:
            if batch.defect_quantity > 0:
                violations.extend(ValidationRules.validate_quality(batch))

        damaged_units = round(damaged_units, 2)
        claim_value = round(claim_value, 2)
        usable_inventory_after = round(sum(i.quantity_on_hand for i in selected_items), 2)

        recommendations = [
            f"Submit formal supplier/carrier RMA claim for {claim_value:,.2f} across quarantined lots.",
            "Audit warehouse handling SOPs and protective packaging specs.",
        ]

        has_critical = any(e.severity == "critical" for e in events)
        status: ResultStatus = (
            "failure"
            if (violations or has_critical)
            else ("warning" if damaged_units > 0 else "success")
        )
        elapsed_ms = round((time.perf_counter() - start_time) * 1000.0, 3)

        return ScenarioResult(
            scenario_name=self.name,
            module=self.module,
            status=status,
            events=events,
            metrics={
                "damaged_units": damaged_units,
                "damage_percent": damage_percent,
                "claim_value": claim_value,
                "quarantine_days": quarantine_days,
                "quarantined_batches": len(created_batches),
                "usable_inventory_before": usable_inventory_before,
                "usable_inventory_after": usable_inventory_after,
            },
            violations=violations,
            recommendations=recommendations,
            execution_time_ms=elapsed_ms,
            simulation_days=cfg.simulation_days,
        )
