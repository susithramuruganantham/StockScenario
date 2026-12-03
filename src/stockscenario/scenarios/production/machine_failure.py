"""Production machine failure disruption scenario."""

from __future__ import annotations

import random
import time
from typing import Any, ClassVar

from stockscenario.adapters.simpy_adapter import SimpyAdapter
from stockscenario.config import Settings
from stockscenario.core.events import ScenarioEvent
from stockscenario.core.results import ResultStatus, ScenarioResult
from stockscenario.models import Machine, ProductionOrder, normalize_erp_state
from stockscenario.validation.rules import ValidationRules
from stockscenario.workflows.dependencies import WorkflowDependencies


class MachineFailureScenario:
    """Simulates unplanned shop-floor machine breakdowns and capacity loss."""

    name: str = "machine_failure"
    description: str = (
        "Simulates unplanned breakdown of production equipment for N days, "
        "quantifying lost capacity, delayed work orders, and repair costs."
    )
    module: str = "production"
    tags: ClassVar[list[str]] = ["production", "machine", "downtime", "maintenance"]

    def run(
        self,
        state: Any = None,
        config: Settings | None = None,
        **kwargs: Any,
    ) -> ScenarioResult:
        """Execute the machine failure scenario simulation."""
        start_time = time.perf_counter()
        cfg = Settings(**config) if isinstance(config, dict) else (config or Settings())
        erp_state = normalize_erp_state(state, seed=cfg.random_seed)

        machines: list[Machine] = erp_state["machines"]
        orders: list[ProductionOrder] = erp_state["production_orders"]

        if not machines:
            raise ValueError("At least one Machine is required for machine_failure.")

        down_days = int(kwargs.get("down_days", kwargs.get("downtime_days", 5)))
        if down_days < 0:
            raise ValueError(f"down_days must be >= 0, got {down_days}")

        rng = random.Random(cfg.random_seed)
        requested_machines: list[str] | None = kwargs.get("machine_ids")
        if requested_machines:
            failed_machines = [m for m in machines if m.machine_id in requested_machines]
            if not failed_machines:
                raise ValueError(f"No matching machines found for {requested_machines}")
        else:
            machine_count = int(kwargs.get("machine_count", 1))
            machine_count = max(1, min(machine_count, len(machines)))
            failed_machines = rng.sample(machines, k=machine_count)

        failed_ids = {m.machine_id for m in failed_machines}
        events: list[ScenarioEvent] = []
        affected_order_ids: list[str] = []
        repair_cost_estimate = 0.0

        total_fleet_capacity = sum(
            max(m.capacity_per_day, 0.0) * max(m.availability, 0.0) * cfg.simulation_days
            for m in machines
        )
        lost_capacity = 0.0

        def failure_process(
            env: Any,
            timeline: list[dict[str, Any]],
            sim_state: dict[str, Any],
            sim_metrics: dict[str, Any],
            **_unused: Any,
        ) -> Any:
            nonlocal repair_cost_estimate, lost_capacity
            step_init = 0.25 if cfg.simulation_days <= 1 else 1.0
            yield env.timeout(step_init)
            sim_metrics["ticks_processed"] += 1

            effective_down = min(down_days, cfg.simulation_days)
            for machine in failed_machines:
                machine.availability = 0.0
                machine.maintenance_schedule.append(
                    {"day": float(env.now), "duration_days": down_days, "type": "emergency_repair"}
                )
                cap_loss = machine.capacity_per_day * effective_down
                lost_capacity += cap_loss
                # Repair cost: base callout ($2,500) + $1,200/day downtime + capacity factor
                repair_cost_estimate += (
                    2500.0 + (down_days * 1200.0) + (machine.capacity_per_day * 15.0)
                )
                sim_metrics["disruptions_triggered"] += 1

                timeline.append(
                    {
                        "timestamp": float(env.now),
                        "event_type": "machine_breakdown",
                        "module": "production",
                        "machine_id": machine.machine_id,
                        "down_days": down_days,
                    }
                )
                events.append(
                    ScenarioEvent(
                        event_type="machine_breakdown",
                        module="production",
                        severity="critical" if down_days >= 5 else "high",
                        timestamp=float(env.now),
                        affected_items=[machine.machine_id],
                        impact_data={
                            "machine_name": machine.name,
                            "down_days": down_days,
                            "lost_capacity_units": round(cap_loss, 2),
                        },
                        cascades_to=WorkflowDependencies.get_affected_modules("production")
                        if cfg.enable_cross_module_impact
                        else [],
                        description=f"Machine {machine.name} failed; offline for {down_days} day(s).",
                    )
                )

            for order in orders:
                if order.machine_id in failed_ids and order.status not in (
                    "completed",
                    "cancelled",
                ):
                    if down_days > 0:
                        order.status = "delayed"
                        order.end_date += float(down_days)
                    affected_order_ids.append(order.order_id)

            if affected_order_ids and down_days > 0:
                events.append(
                    ScenarioEvent(
                        event_type="production_orders_delayed",
                        module="production",
                        severity="high",
                        timestamp=float(env.now),
                        affected_items=list(affected_order_ids),
                        impact_data={"delayed_order_count": len(affected_order_ids)},
                        cascades_to=["inventory", "quality"]
                        if cfg.enable_cross_module_impact
                        else [],
                        description=f"{len(affected_order_ids)} production order(s) delayed due to equipment downtime.",
                    )
                )
                if cfg.enable_cross_module_impact:
                    events.append(
                        ScenarioEvent(
                            event_type="finished_goods_supply_delay",
                            module="inventory",
                            severity="medium",
                            timestamp=float(env.now),
                            affected_items=[
                                o.product_id for o in orders if o.order_id in affected_order_ids
                            ],
                            impact_data={"delayed_orders": len(affected_order_ids)},
                            cascades_to=[],
                            description="Machine downtime delayed planned finished-goods replenishment.",
                        )
                    )
                    events.append(
                        ScenarioEvent(
                            event_type="post_repair_quality_inspection_required",
                            module="quality",
                            severity="medium",
                            timestamp=float(env.now),
                            affected_items=list(failed_ids),
                            impact_data={"machines_requiring_recalibration": len(failed_ids)},
                            cascades_to=[],
                            description="First-article QC inspection required after emergency machine repair.",
                        )
                    )

            wait_repair = min(
                float(max(0, effective_down - 1)),
                max(0.0, float(cfg.simulation_days) - float(env.now) - 0.1),
            )
            if wait_repair > 0:
                yield env.timeout(wait_repair)
                sim_metrics["ticks_processed"] += wait_repair

            # Restore availability after repair window
            for machine in failed_machines:
                machine.availability = 0.90

            remaining = max(0.0, float(cfg.simulation_days) - float(env.now))
            if remaining > 0:
                yield env.timeout(remaining)
                sim_metrics["ticks_processed"] += remaining

        adapter = SimpyAdapter()
        adapter.setup(cfg)
        adapter.run_simulation(
            self,
            erp_state,
            duration_days=cfg.simulation_days,
            process_factory=failure_process,
        )

        capacity_loss_percent = (
            round(min(100.0, (lost_capacity / total_fleet_capacity) * 100.0), 2)
            if total_fleet_capacity > 0
            else 0.0
        )
        repair_cost_estimate = round(repair_cost_estimate, 2)

        violations: list[str] = []
        for order in orders:
            violations.extend(ValidationRules.validate_production(order))

        recommendations = [
            "Route delayed orders to alternate available work centers or add overtime shifts.",
            "Increase preventive maintenance cadence and stock critical spare parts on-site.",
        ]

        has_critical = any(e.severity == "critical" for e in events)
        status: ResultStatus = (
            "failure"
            if (violations or has_critical)
            else ("warning" if down_days > 0 else "success")
        )
        elapsed_ms = round((time.perf_counter() - start_time) * 1000.0, 3)

        return ScenarioResult(
            scenario_name=self.name,
            module=self.module,
            status=status,
            events=events,
            metrics={
                "machines_failed": len(failed_machines),
                "capacity_loss_percent": capacity_loss_percent,
                "affected_orders": len(affected_order_ids),
                "repair_cost_estimate": repair_cost_estimate,
                "down_days": down_days,
                "affected_order_ids": affected_order_ids,
            },
            violations=violations,
            recommendations=recommendations,
            execution_time_ms=elapsed_ms,
            simulation_days=cfg.simulation_days,
        )
