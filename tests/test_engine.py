"""Tests for ScenarioEngine, ScenarioRegistry, Settings, Results, and SimpyAdapter."""

from __future__ import annotations

from typing import Any, ClassVar

import pytest
from pydantic import ValidationError

from stockscenario import (
    ScenarioEngine,
    ScenarioEvent,
    ScenarioRegistry,
    ScenarioResult,
    Settings,
)
from stockscenario.adapters import SimpyAdapter


@pytest.fixture
def engine() -> ScenarioEngine:
    return ScenarioEngine(config=Settings(simulation_days=15, random_seed=42))


def test_settings_defaults_and_validation() -> None:
    cfg = Settings()
    assert cfg.simulation_days == 30
    assert cfg.random_seed == 42
    assert cfg.currency == "USD"
    assert cfg.enable_cross_module_impact is True

    with pytest.raises(ValidationError):
        Settings(simulation_days=0)

    with pytest.raises(ValidationError):
        Settings(log_level="INVALID_LEVEL")


def test_engine_initializes_all_builtin_scenarios(engine: ScenarioEngine) -> None:
    registry = engine.get_registry()
    assert isinstance(registry, ScenarioRegistry)
    all_scenarios = registry.list_all()
    assert len(all_scenarios) == 8

    names = {item["name"] for item in all_scenarios}
    assert names == {
        "stock_shortage",
        "demand_spike",
        "delivery_delay",
        "order_cancellation",
        "machine_failure",
        "production_delay",
        "damaged_goods",
        "batch_rejection",
    }

    assert len(registry.filter_by_module("inventory")) == 2
    assert len(registry.filter_by_tag("delay")) >= 2


def test_register_and_run_custom_scenario(engine: ScenarioEngine) -> None:
    class CustomDisruptionScenario:
        name = "custom_outage"
        description = "Custom warehouse power outage"
        module = "inventory"
        tags: ClassVar[list[str]] = ["custom", "outage"]

        def run(
            self, state: Any = None, config: Settings | None = None, **kwargs: Any
        ) -> ScenarioResult:
            days = config.simulation_days if config else 10
            ev = ScenarioEvent(
                event_type="power_outage",
                module="inventory",
                severity="medium",
                timestamp=1.0,
                affected_items=["WH-NORTH"],
            )
            return ScenarioResult(
                scenario_name=self.name,
                module=self.module,
                status="warning",
                events=[ev],
                metrics={"outage_hours": kwargs.get("hours", 4)},
                simulation_days=days,
            )

    engine.register_scenario(CustomDisruptionScenario)
    res = engine.run("custom_outage", hours=8)
    assert res.scenario_name == "custom_outage"
    assert res.status == "warning"
    assert res.metrics["outage_hours"] == 8
    assert res.simulation_days == 15


def test_run_unknown_scenario_raises_key_error(engine: ScenarioEngine) -> None:
    with pytest.raises(KeyError, match="not registered"):
        engine.run("non_existent_scenario")


@pytest.mark.parametrize(
    "batch_names",
    [
        ["stock_shortage", "delivery_delay"],
        ["machine_failure", "batch_rejection", "demand_spike"],
    ],
)
def test_run_batch_and_run_all(engine: ScenarioEngine, batch_names: list[str]) -> None:
    batch_results = engine.run_batch(batch_names)
    assert len(batch_results) == len(batch_names)
    for res, expected_name in zip(batch_results, batch_names):
        assert res.scenario_name == expected_name
        assert res.execution_time_ms >= 0

    all_results = engine.run_all()
    assert len(all_results) == 8
    analysis = engine.analyze_impact(all_results)
    assert 0.0 <= analysis["risk_score"] <= 100.0
    assert analysis["total_financial_impact"] > 0


def test_run_batch_enforces_max_scenarios_limit() -> None:
    cfg = Settings(max_scenarios_per_run=2)
    limited_engine = ScenarioEngine(config=cfg)
    with pytest.raises(ValueError, match="max_scenarios_per_run"):
        limited_engine.run_batch(["stock_shortage", "demand_spike", "delivery_delay"])


def test_scenario_result_helpers_and_simpy_adapter() -> None:
    critical = ScenarioEvent(
        event_type="crit", module="inventory", severity="critical", timestamp=1.0
    )
    minor = ScenarioEvent(event_type="minor", module="inventory", severity="low", timestamp=2.0)
    res = ScenarioResult(
        scenario_name="test_res",
        module="inventory",
        status="failure",
        events=[critical, minor],
        metrics={"cost": 100.0},
        simulation_days=10,
    )
    assert len(res.critical_events()) == 1
    assert res.summary()["critical_event_count"] == 1
    assert res.to_dict()["scenario_name"] == "test_res"

    adapter = SimpyAdapter()
    assert adapter.get_name() == "simpy"
    sim_out = adapter.run_simulation(object(), {}, duration_days=7)
    assert sim_out["simpy_now"] == 7
    assert sim_out["metrics"]["ticks_processed"] == 7
