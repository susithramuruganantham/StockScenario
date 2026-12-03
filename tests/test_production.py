"""Tests for ProductionOrder, Machine, and production scenarios."""

from __future__ import annotations

import pytest

from stockscenario.config import Settings
from stockscenario.models import Machine, ProductionOrder, create_default_state
from stockscenario.scenarios.production import MachineFailureScenario, ProductionDelayScenario


@pytest.fixture
def production_state() -> dict:
    return create_default_state(seed=42)


def test_production_models_defaults() -> None:
    machine = Machine(machine_id="M-99", name="Laser Cutter", capacity_per_day=80.0)
    assert machine.availability == 0.95
    assert machine.failure_rate == 0.02

    order = ProductionOrder(order_id="PO-99", product_id="PROD-Z", quantity=50.0)
    assert order.status == "planned"
    assert order.start_date <= order.end_date


@pytest.mark.parametrize("down_days", [0, 3, 7])
def test_machine_failure_scenario(production_state: dict, down_days: int) -> None:
    scenario = MachineFailureScenario()
    cfg = Settings(simulation_days=25, random_seed=42)
    result = scenario.run(
        state=production_state,
        config=cfg,
        down_days=down_days,
        machine_ids=["M-001"],
    )

    assert result.scenario_name == "machine_failure"
    assert result.module == "production"
    assert result.metrics["machines_failed"] == 1
    assert result.metrics["repair_cost_estimate"] > 0
    if down_days > 0:
        assert result.metrics["capacity_loss_percent"] > 0
        assert result.metrics["affected_orders"] >= 1
    else:
        assert result.metrics["capacity_loss_percent"] == 0.0


def test_machine_failure_error_cases(production_state: dict) -> None:
    scenario = MachineFailureScenario()
    with pytest.raises(ValueError, match="down_days"):
        scenario.run(state=production_state, down_days=-1)

    with pytest.raises(ValueError, match="At least one Machine"):
        scenario.run(state={"machines": []})

    with pytest.raises(ValueError, match="No matching machines"):
        scenario.run(state=production_state, machine_ids=["M-MISSING"])


@pytest.mark.parametrize(("delay_days", "expected_breaches_min"), [(1, 0), (5, 3)])
def test_production_delay_scenario(
    production_state: dict,
    delay_days: int,
    expected_breaches_min: int,
) -> None:
    scenario = ProductionDelayScenario()
    cfg = Settings(simulation_days=25, random_seed=42)
    result = scenario.run(
        state=production_state,
        config=cfg,
        delay_days=delay_days,
        sla_buffer_days=2.0,
    )

    assert result.scenario_name == "production_delay"
    assert result.metrics["delayed_orders"] >= 1
    assert result.metrics["avg_delay_days"] >= delay_days
    assert result.metrics["sla_breaches"] >= expected_breaches_min
    assert 0.0 <= result.metrics["customer_impact_score"] <= 100.0


def test_production_delay_error_cases(production_state: dict) -> None:
    scenario = ProductionDelayScenario()
    with pytest.raises(ValueError, match="delay_days"):
        scenario.run(state=production_state, delay_days=-3)

    with pytest.raises(ValueError, match="At least one ProductionOrder"):
        scenario.run(state={"production_orders": []})

    with pytest.raises(ValueError, match="No matching production orders"):
        scenario.run(state=production_state, order_ids=["PRD-NONE"])
