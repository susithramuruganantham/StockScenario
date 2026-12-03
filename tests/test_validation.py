"""Tests for ValidationRules and ScenarioComparator."""

from __future__ import annotations

import pytest

from stockscenario.core.events import ScenarioEvent
from stockscenario.core.results import ScenarioResult
from stockscenario.models import (
    InventoryItem,
    InventoryState,
    ProductionOrder,
    QualityBatch,
    Supplier,
)
from stockscenario.validation import ScenarioComparator, ValidationRules


@pytest.fixture
def baseline_and_severe_results() -> tuple[ScenarioResult, ScenarioResult]:
    baseline = ScenarioResult(
        scenario_name="baseline",
        module="inventory",
        status="success",
        events=[
            ScenarioEvent(event_type="low_stock", module="inventory", severity="low", timestamp=1.0)
        ],
        metrics={"financial_impact": 500.0, "recovery_days": 1.0},
        violations=[],
    )
    severe = ScenarioResult(
        scenario_name="severe",
        module="inventory",
        status="failure",
        events=[
            ScenarioEvent(
                event_type="stockout", module="inventory", severity="critical", timestamp=1.0
            ),
            ScenarioEvent(event_type="halt", module="production", severity="high", timestamp=2.0),
        ],
        metrics={"financial_impact": 15000.0, "recovery_days": 7.0},
        violations=["Safety stock breached"],
    )
    return baseline, severe


def test_validate_inventory_rules() -> None:
    valid_item = InventoryItem(
        item_id="I1",
        name="Valid",
        sku="V1",
        quantity_on_hand=50.0,
        reorder_point=20.0,
        reorder_quantity=100.0,
        unit_cost=10.0,
        lead_time_days=4,
        safety_stock=10.0,
    )
    assert ValidationRules.validate_inventory(InventoryState(items={"I1": valid_item})) == []

    bad_rop = InventoryItem(
        item_id="I2",
        name="BadROP",
        sku="V2",
        quantity_on_hand=10.0,
        reorder_point=0.0,
        reorder_quantity=50.0,
        unit_cost=10.0,
        lead_time_days=4,
        safety_stock=-5.0,
    )
    # Bypass Pydantic validator via model_construct for negative qty check
    neg_qty = InventoryItem.model_construct(
        item_id="I3",
        name="NegQty",
        sku="V3",
        quantity_on_hand=-1.0,
        reorder_point=10.0,
        reorder_quantity=20.0,
        unit_cost=5.0,
        lead_time_days=2,
        supplier_ids=[],
        warehouse_location="MAIN",
        demand_rate=1.0,
        safety_stock=0.0,
    )
    violations = ValidationRules.validate_inventory(
        InventoryState(items={"I2": bad_rop, "I3": neg_qty})
    )
    assert len(violations) == 3


def test_validate_supplier_and_production_rules() -> None:
    bad_sup = Supplier(
        supplier_id="S1",
        name="BadSup",
        reliability_score=1.5,
        avg_lead_time_days=0,
    )
    sup_violations = ValidationRules.validate_supplier(bad_sup)
    assert len(sup_violations) == 2

    bad_order = ProductionOrder(
        order_id="P1",
        product_id="PR1",
        quantity=10.0,
        start_date=10.0,
        end_date=5.0,
        defect_rate=1.2,
    )
    prod_violations = ValidationRules.validate_production(bad_order)
    assert len(prod_violations) == 2


@pytest.mark.parametrize(
    ("defect_qty", "prev_status", "new_status", "expected_count"),
    [
        (2.0, "pending", "passed", 0),
        (6.0, "pending", "failed", 1),  # >= 5% defect threshold
        (6.0, "failed", "passed", 3),  # >=5%, passed with >=5%, AND failed->passed transition
    ],
)
def test_validate_quality_rules(
    defect_qty: float,
    prev_status: str,
    new_status: str,
    expected_count: int,
) -> None:
    batch = QualityBatch(
        batch_id="QB-T",
        product_id="P1",
        quantity=100.0,
        defect_quantity=defect_qty,
        status=new_status,  # type: ignore[arg-type]
    )
    violations = ValidationRules.validate_quality(batch, previous_status=prev_status)
    assert len(violations) == expected_count


def test_validate_scenario_result_rules() -> None:
    bad_result = ScenarioResult(
        scenario_name="",
        module="unknown_mod",
        status="success",
        violations=["Should not be success"],
        execution_time_ms=-1.0,
        simulation_days=0,
        events=[ScenarioEvent(event_type="e", module="inventory", severity="low", timestamp=-2.0)],
    )
    issues = ValidationRules.validate_scenario_result(bad_result)
    assert len(issues) == 6


def test_scenario_comparator(
    baseline_and_severe_results: tuple[ScenarioResult, ScenarioResult],
) -> None:
    baseline, severe = baseline_and_severe_results
    comp = ScenarioComparator()

    comparison = comp.compare(baseline, severe)
    assert comparison["regression_detected"] is True
    assert comparison["event_count_diff"] == 1
    assert comparison["metrics_diff"]["financial_impact"]["delta"] == 14500.0

    ranked = comp.rank_scenarios([baseline, severe], by="risk_score")
    assert ranked[0].scenario_name == "severe"
    assert comp.find_worst_case([baseline, severe]).scenario_name == "severe"

    with pytest.raises(ValueError, match="empty"):
        comp.find_worst_case([])
