"""Tests for Supplier model and supplier disruption scenarios."""

from __future__ import annotations

import pytest

from stockscenario.config import Settings
from stockscenario.models import Supplier, create_default_state
from stockscenario.scenarios.supplier import DeliveryDelayScenario, OrderCancellationScenario


@pytest.fixture
def sample_erp_state() -> dict:
    return create_default_state(seed=42)


@pytest.mark.parametrize(
    ("reliability", "variance", "disruptions", "expected_risk"),
    [
        (0.95, 1, [], "low"),
        (0.78, 2, [], "medium"),
        (0.65, 2, [], "high"),
        (0.45, 2, [], "critical"),
        (0.90, 2, [{"d": 1}, {"d": 2}, {"d": 3}], "high"),
        (0.90, 2, [{"d": i} for i in range(5)], "critical"),
    ],
)
def test_supplier_risk_level_classification(
    reliability: float,
    variance: int,
    disruptions: list[dict],
    expected_risk: str,
) -> None:
    sup = Supplier(
        supplier_id="SUP-T",
        name="Test Supplier",
        reliability_score=reliability,
        lead_time_variance_days=variance,
        disruption_history=disruptions,
    )
    assert sup.risk_level == expected_risk


@pytest.mark.parametrize("delay_days", [0, 3, 9])
def test_delivery_delay_scenario(sample_erp_state: dict, delay_days: int) -> None:
    scenario = DeliveryDelayScenario()
    cfg = Settings(simulation_days=20, random_seed=42)
    result = scenario.run(
        state=sample_erp_state,
        config=cfg,
        delay_days=delay_days,
        supplier_id="SUP-001",
    )

    assert result.scenario_name == "delivery_delay"
    assert result.module == "supplier"
    assert result.metrics["delay_days"] == delay_days
    assert result.metrics["affected_items"] >= 1
    if delay_days == 0:
        assert result.metrics["financial_impact"] == 0.0
    else:
        assert result.metrics["financial_impact"] > 0.0


def test_delivery_delay_error_handling(sample_erp_state: dict) -> None:
    scenario = DeliveryDelayScenario()
    with pytest.raises(ValueError, match="delay_days"):
        scenario.run(state=sample_erp_state, delay_days=-2)

    with pytest.raises(ValueError, match="not found"):
        scenario.run(state=sample_erp_state, supplier_id="SUP-UNKNOWN")

    with pytest.raises(ValueError, match="At least one Supplier"):
        scenario.run(state={"suppliers": []})


def test_order_cancellation_with_backup_available(sample_erp_state: dict) -> None:
    scenario = OrderCancellationScenario()
    cfg = Settings(simulation_days=20, random_seed=42)
    result = scenario.run(state=sample_erp_state, config=cfg, supplier_id="SUP-001")

    assert result.scenario_name == "order_cancellation"
    assert result.metrics["cancelled_orders"] >= 1
    assert result.metrics["alternative_found"] is True
    assert result.metrics["sourcing_gap_units"] > 0
    assert result.metrics["cost_premium"] > 0


def test_order_cancellation_all_suppliers_and_errors(sample_erp_state: dict) -> None:
    scenario = OrderCancellationScenario()
    result = scenario.run(state=sample_erp_state, cancel_all=True)

    assert result.metrics["cancelled_orders"] >= 4
    assert result.metrics["alternative_found"] is False
    assert result.status == "failure"
    assert any(e.severity == "critical" for e in result.events)

    with pytest.raises(ValueError, match="not found"):
        scenario.run(state=sample_erp_state, supplier_id="SUP-NONE")
