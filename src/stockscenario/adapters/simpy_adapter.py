"""SimPy discrete-event simulation adapter for StockScenario."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import simpy

from stockscenario.adapters.base import BaseAdapter
from stockscenario.config import Settings
from stockscenario.models.inventory import InventoryState


class SimpyAdapter(BaseAdapter):
    """Runs discrete-event ERP disruption simulations using SimPy."""

    def get_name(self) -> str:
        """Return adapter identifier."""
        return "simpy"

    def run_simulation(
        self,
        scenario: Any,
        state: Any,
        duration_days: int = 30,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Execute a discrete-event simulation over duration_days using SimPy.

        Supports:
        - Custom ``process_factory(env, timeline, state, kwargs)`` callbacks from scenarios
        - Generic daily ERP tick + disruption event simulation when no custom factory is given
        """
        if not self._is_setup:
            self.setup(Settings(simulation_days=duration_days))

        days = max(1, int(duration_days))
        env = simpy.Environment()
        events_timeline: list[dict[str, Any]] = []
        sim_metrics: dict[str, Any] = {
            "duration_days": days,
            "ticks_processed": 0,
            "disruptions_triggered": 0,
        }

        process_factory: Callable[..., Any] | None = kwargs.get("process_factory")
        if process_factory is None and hasattr(scenario, "build_simpy_process"):
            process_factory = scenario.build_simpy_process

        if process_factory is not None:
            env.process(process_factory(env, events_timeline, state, sim_metrics, **kwargs))
        else:
            env.process(
                self._generic_erp_process(
                    env=env,
                    scenario=scenario,
                    state=state,
                    duration_days=days,
                    events_timeline=events_timeline,
                    sim_metrics=sim_metrics,
                    **kwargs,
                )
            )

        env.run(until=days)

        return {
            "events_timeline": events_timeline,
            "final_state": state,
            "metrics": sim_metrics,
            "simpy_now": env.now,
        }

    def _generic_erp_process(
        self,
        env: simpy.Environment,
        scenario: Any,
        state: Any,
        duration_days: int,
        events_timeline: list[dict[str, Any]],
        sim_metrics: dict[str, Any],
        **kwargs: Any,
    ) -> Any:
        """Default SimPy process simulating daily demand, replenishment, and disruption injection."""
        disruption_day = float(
            kwargs.get("disruption_day", min(1.0, max(0.0, duration_days - 0.5)))
        )
        if disruption_day >= duration_days:
            disruption_day = max(0.0, duration_days - 0.5)
        scenario_name = getattr(scenario, "name", str(scenario))
        module_name = getattr(scenario, "module", "general")

        # Schedule the disruption marker event
        def disruption_process() -> Any:
            yield env.timeout(disruption_day)
            sim_metrics["disruptions_triggered"] += 1
            events_timeline.append(
                {
                    "timestamp": float(env.now),
                    "event_type": f"{scenario_name}_triggered",
                    "module": module_name,
                    "details": {"day": env.now},
                }
            )

        env.process(disruption_process())

        inv_state = self._extract_inventory(state)
        stockout_days = 0
        sim_metrics["stockout_days"] = 0
        for day in range(duration_days):
            sim_metrics["ticks_processed"] += 1

            if inv_state is not None:
                daily_stockouts = 0
                for item in inv_state.items.values():
                    if item.demand_rate > 0:
                        item.quantity_on_hand = max(0.0, item.quantity_on_hand - item.demand_rate)
                    if item.quantity_on_hand <= 0:
                        daily_stockouts += 1
                if daily_stockouts > 0:
                    stockout_days += 1
                    sim_metrics["stockout_days"] = stockout_days
                    events_timeline.append(
                        {
                            "timestamp": float(env.now),
                            "event_type": "daily_stockout_check",
                            "module": "inventory",
                            "details": {"day": day + 1, "stockout_count": daily_stockouts},
                        }
                    )
            yield env.timeout(1)

    @staticmethod
    def _extract_inventory(state: Any) -> InventoryState | None:
        if isinstance(state, InventoryState):
            return state
        if isinstance(state, dict):
            inv = state.get("inventory")
            if isinstance(inv, InventoryState):
                return inv
        return None
