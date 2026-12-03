"""Tests for QualityBatch model and quality disruption scenarios."""

from __future__ import annotations

import pytest

from stockscenario.config import Settings
from stockscenario.models import InventoryState, QualityBatch, create_default_state
from stockscenario.scenarios.quality import BatchRejectionScenario, DamagedGoodsScenario


@pytest.fixture
def quality_state() -> dict:
    return create_default_state(seed=42)


def test_quality_batch_defect_rate_computed() -> None:
    batch = QualityBatch(batch_id="QB-1", product_id="P-1", quantity=200.0, defect_quantity=10.0)
    assert batch.defect_rate == 0.05

    zero_qty = QualityBatch(batch_id="QB-0", product_id="P-1", quantity=0.0, defect_quantity=0.0)
    assert zero_qty.defect_rate == 0.0


@pytest.mark.parametrize("damage_percent", [0.0, 15.0, 35.0])
def test_damaged_goods_scenario(quality_state: dict, damage_percent: float) -> None:
    scenario = DamagedGoodsScenario()
    cfg = Settings(simulation_days=20, random_seed=42)
    result = scenario.run(
        state=quality_state,
        config=cfg,
        damage_percent=damage_percent,
        quarantine_days=6,
    )

    assert result.scenario_name == "damaged_goods"
    assert result.module == "quality"
    assert result.metrics["damage_percent"] == damage_percent
    assert result.metrics["quarantine_days"] == 6
    if damage_percent == 0.0:
        assert result.metrics["damaged_units"] == 0.0
        assert result.metrics["claim_value"] == 0.0
    else:
        assert result.metrics["damaged_units"] > 0.0
        assert result.metrics["claim_value"] > 0.0


def test_damaged_goods_error_cases(quality_state: dict) -> None:
    scenario = DamagedGoodsScenario()
    with pytest.raises(ValueError, match="damage_percent"):
        scenario.run(state=quality_state, damage_percent=120.0)

    with pytest.raises(ValueError, match="quarantine_days"):
        scenario.run(state=quality_state, quarantine_days=-1)

    with pytest.raises(ValueError, match="at least one item"):
        scenario.run(state=InventoryState(items={}))


def test_batch_rejection_scenario(quality_state: dict) -> None:
    scenario = BatchRejectionScenario()
    cfg = Settings(simulation_days=20, random_seed=42)
    result = scenario.run(
        state=quality_state,
        config=cfg,
        rejected_count=2,
        defect_rate=0.14,
        rework_ratio=0.5,
    )

    assert result.scenario_name == "batch_rejection"
    assert result.module == "quality"
    assert result.status == "failure"
    assert result.metrics["rejected_batches"] == 2
    assert result.metrics["rework_cost"] > 0
    assert result.metrics["scrap_value"] > 0
    assert result.metrics["supply_gap"] > 0
    assert any("5%" in v or "defect_rate" in v for v in result.violations)


def test_batch_rejection_error_cases(quality_state: dict) -> None:
    scenario = BatchRejectionScenario()
    with pytest.raises(ValueError, match="defect_rate"):
        scenario.run(state=quality_state, defect_rate=1.5)

    with pytest.raises(ValueError, match="At least one QualityBatch"):
        scenario.run(state={"quality_batches": []})

    with pytest.raises(ValueError, match="No matching batches"):
        scenario.run(state=quality_state, batch_ids=["QB-NONEXISTENT"])
