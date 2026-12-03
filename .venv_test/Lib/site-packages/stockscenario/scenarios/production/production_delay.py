"""Production schedule delay disruption scenario."""

from __future__ import annotations

import random
import time
from typing import Any, ClassVar

from stockscenario.adapters.simpy_adapter import SimpyAdapter
from stockscenario.config import Settings
from stockscenario.core.events import ScenarioEvent
from stockscenario.core.results import ResultStatus, ScenarioResult
from stockscenario.models import ProductionOrder, normalize_erp_state
from stockscenario.validation.rules import ValidationRules
from stockscenario.workflows.dependencies import WorkflowDependencies


class ProductionDelayScenario:
    """Simulates manufacturing schedule delays and downstream SLA breach impacts."""

    name: str = "production_delay"
    description: str = (
        "Simulates production work order delays of N days and evaluates "
        "customer delivery SLA breaches and downstream inventory impact."
    )
    module: str = "production"
    tags: ClassVar[list[str]] = ["production", "delay", "sla", "schedule"]

    def run(
        self,
        state: Any = None,
        config: Settings | None = None,
        **kwargs: Any,
    ) -> ScenarioResult:
        """Execute the production delay scenario simulation."""
        start_time = time.perf_counter()
        cfg = Settings(**config) if isinstance(config, dict) else (config or Settings())
        erp_state = normalize_erp_state(state, seed=cfg.random_seed)

        orders: list[ProductionOrder] = erp_state["production_orders"]
        if not orders:
            raise ValueError("At least one ProductionOrder is required for production_delay.")

        delay_days = int(kwargs.get("delay_days", 4))
        if delay_days < 0:
            raise ValueError(f"delay_days must be >= 0, got {delay_days}")

        sla_buffer_days = float(kwargs.get("sla_buffer_days", 2.0))
        target_ids: list[str] | None = kwargs.get("order_ids")
        if target_ids:
            target_orders = [o for o in orders if o.order_id in target_ids]
            if not target_orders:
                raise ValueError(f"No matching production orders found for {target_ids}")
        else:
            target_orders = [o for o in orders if o.status not in ("completed", "cancelled")]
            if not target_orders:
                target_orders = list(orders)

        rng = random.Random(cfg.random_seed)
        events: list[ScenarioEvent] = []
        applied_delays: list[float] = []
        sla_breaches = 0
        total_delayed_units = 0.0

        def delay_process(
            env: Any,
            timeline: list[dict[str, Any]],
            sim_state: dict[str, Any],
            sim_metrics: dict[str, Any],
            **_unused: Any,
        ) -> Any:
            nonlocal sla_breaches, total_delayed_units
            step_init = 0.25 if cfg.simulation_days <= 1 else 1.0
            yield env.timeout(step_init)
            sim_metrics["ticks_processed"] += 1

            for order in target_orders:
                jitter = rng.choice([0, 0, 1]) if delay_days > 0 else 0
                order_delay = float(delay_days + jitter)
                order.end_date += order_delay
                if order_delay > 0:
                    order.status = "delayed"
                applied_delays.append(order_delay)
                total_delayed_units += order.quantity

                breached = order_delay > sla_buffer_days
                if breached:
                    sla_breaches += 1

                sim_metrics["disruptions_triggered"] += 1
                timeline.append(
                    {
                        "timestamp": float(env.now),
                        "event_type": "production_order_delayed",
                        "module": "production",
                        "order_id": order.order_id,
                        "delay_days": order_delay,
                        "sla_breach": breached,
                    }
                )

            avg_d = sum(applied_delays) / len(applied_delays) if applied_delays else 0.0
            events.append(
                ScenarioEvent(
                    event_type="production_schedule_delay",
                    module="production",
                    severity="critical"
                    if sla_breaches >= 2
                    else ("high" if sla_breaches == 1 else "medium"),
                    timestamp=float(env.now),
                    affected_items=[o.order_id for o in target_orders],
                    impact_data={
                        "delayed_orders": len(target_orders),
                        "avg_delay_days": round(avg_d, 2),
                        "sla_breaches": sla_breaches,
                    },
                    cascades_to=WorkflowDependencies.get_affected_modules("production")
                    if cfg.enable_cross_module_impact
                    else [],
                    description=f"{len(target_orders)} production order(s) delayed (avg {avg_d:.1f} days); {sla_breaches} SLA breach(es).",
                )
            )

            if cfg.enable_cross_module_impact and sla_breaches > 0:
                events.append(
                    ScenarioEvent(
                        event_type="finished_goods_shortfall_risk",
                        module="inventory",
                        severity="high",
                        timestamp=float(env.now),
                        affected_items=[o.product_id for o in target_orders],
                        impact_data={"delayed_output_units": total_delayed_units},
                        cascades_to=[],
                        description="Delayed shop-floor completion reduces finished-goods fulfillment coverage.",
                    )
                )
                events.append(
                    ScenarioEvent(
                        event_type="expedited_quality_release_pressure",
                        module="quality",
                        severity="medium",
                        timestamp=float(env.now),
                        affected_items=[o.order_id for o in target_orders],
                        impact_data={"sla_breaches": sla_breaches},
                        cascades_to=[],
                        description="Compressed inspection window on delayed batches increases QC bottleneck risk.",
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
            process_factory=delay_process,
        )

        avg_delay_days = round(
            sum(applied_delays) / len(applied_delays) if applied_delays else 0.0,
            2,
        )
        breach_ratio = sla_breaches / len(target_orders) if target_orders else 0.0
        customer_impact_score = round(
            min(
                100.0, (avg_delay_days * 10.0) + (breach_ratio * 45.0) + (len(target_orders) * 3.0)
            ),
            2,
        )
        financial_impact = round(
            sla_breaches * 3500.0 + total_delayed_units * avg_delay_days * 2.5, 2
        )

        violations: list[str] = []
        for order in orders:
            violations.extend(ValidationRules.validate_production(order))

        recommendations = [
            "Prioritize SLA-critical orders via expedited shift scheduling or partial batch release.",
            "Communicate revised ETAs proactively to downstream fulfillment and customer teams.",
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
                "delayed_orders": len(target_orders),
                "avg_delay_days": avg_delay_days,
                "sla_breaches": sla_breaches,
                "customer_impact_score": customer_impact_score,
                "financial_impact": financial_impact,
            },
            violations=violations,
            recommendations=recommendations,
            execution_time_ms=elapsed_ms,
            simulation_days=cfg.simulation_days,
        )
