"""Tests for inventory domain models, adapters, and inventory scenarios."""

from __future__ import annotations

import math

import pytest
from pydantic import ValidationError

from stockscenario.adapters import StockpylAdapter
from stockscenario.config import Settings
from stockscenario.models import InventoryItem, InventoryState, create_default_state
from stockscenario.scenarios.inventory import DemandSpikeScenario, StockShortageScenario


@pytest.fixture
def sample_inventory_state() -> InventoryState:
    return create_default_state()["inventory"]


def test_inventory_item_properties_and_validator() -> None:
    healthy = InventoryItem(
        item_id="I1",
        name="Widget",
        sku="W-01",
        quantity_on_hand=200.0,
        reorder_point=80.0,
        reorder_quantity=150.0,
        unit_cost=10.0,
        lead_time_days=5,
        demand_rate=10.0,
        safety_stock=30.0,
    )
    assert healthy.is_below_reorder_point is False
    assert healthy.days_of_supply == 20.0
    assert 0.0 <= healthy.stockout_risk_score < 0.4

    low = InventoryItem(
        item_id="I2",
        name="Low Widget",
        sku="W-02",
        quantity_on_hand=20.0,
        reorder_point=80.0,
        reorder_quantity=150.0,
        unit_cost=10.0,
        lead_time_days=5,
        demand_rate=10.0,
        safety_stock=30.0,
    )
    assert low.is_below_reorder_point is True
    assert low.days_of_supply == 2.0
    assert low.stockout_risk_score >= 0.65

    zero_demand = InventoryItem(
        item_id="I3",
        name="Static",
        sku="W-03",
        quantity_on_hand=0.0,
        reorder_point=10.0,
        reorder_quantity=20.0,
        unit_cost=5.0,
        lead_time_days=3,
        demand_rate=0.0,
    )
    assert math.isinf(zero_demand.days_of_supply)
    assert zero_demand.stockout_risk_score == 1.0

    with pytest.raises(ValidationError):
        InventoryItem(
            item_id="BAD",
            name="Bad",
            sku="B-01",
            quantity_on_hand=-5.0,
            reorder_point=10.0,
            reorder_quantity=20.0,
            unit_cost=5.0,
            lead_time_days=3,
        )


def test_inventory_state_computed_properties() -> None:
    state = InventoryState(
        items={
            "A": InventoryItem(
                item_id="A",
                name="Part A",
                sku="PA",
                quantity_on_hand=10.0,
                reorder_point=5.0,
                reorder_quantity=20.0,
                unit_cost=12.5,
                lead_time_days=2,
            ),
            "B": InventoryItem(
                item_id="B",
                name="Part B",
                sku="PB",
                quantity_on_hand=0.0,
                reorder_point=5.0,
                reorder_quantity=20.0,
                unit_cost=50.0,
                lead_time_days=4,
            ),
        }
    )
    assert state.total_value == 125.0
    assert state.stockout_items == ["B"]


@pytest.mark.parametrize("shortage_count", [1, 2, 3])
def test_stock_shortage_scenario_happy_path(shortage_count: int) -> None:
    scenario = StockShortageScenario()
    cfg = Settings(simulation_days=20, random_seed=42)
    result = scenario.run(config=cfg, shortage_count=shortage_count)

    assert result.scenario_name == "stock_shortage"
    assert result.module == "inventory"
    assert result.metrics["stockout_items_count"] == shortage_count
    assert result.metrics["total_financial_impact"] > 0
    assert result.metrics["recovery_days"] >= 1
    assert "affected_production_orders" in result.metrics
    assert any(e.event_type == "inventory_shortage" for e in result.events)


def test_stock_shortage_edge_and_error_cases() -> None:
    scenario = StockShortageScenario()
    empty_state = InventoryState(items={})
    with pytest.raises(ValueError, match="at least one item"):
        scenario.run(state=empty_state)

    with pytest.raises(ValueError, match="affected_item_ids"):
        scenario.run(affected_item_ids=["UNKNOWN-SKU"])


@pytest.mark.parametrize("multiplier", [1.5, 2.5, 4.5])
def test_demand_spike_scenario_parametrized(
    sample_inventory_state: InventoryState,
    multiplier: float,
) -> None:
    scenario = DemandSpikeScenario()
    cfg = Settings(simulation_days=25, random_seed=42)
    result = scenario.run(state=sample_inventory_state, config=cfg, spike_multiplier=multiplier)

    assert result.scenario_name == "demand_spike"
    assert result.metrics["spike_multiplier"] == multiplier
    assert result.metrics["days_until_stockout"] >= 0
    assert result.metrics["emergency_orders_triggered"] >= 1
    assert result.metrics["total_additional_cost"] > 0


def test_demand_spike_invalid_multiplier_and_stockpyl_adapter(
    sample_inventory_state: InventoryState,
) -> None:
    scenario = DemandSpikeScenario()
    with pytest.raises(ValueError, match="spike_multiplier"):
        scenario.run(state=sample_inventory_state, spike_multiplier=0.0)

    adapter = StockpylAdapter()
    assert adapter.get_name() == "stockpyl"
    assert isinstance(adapter.is_available(), bool)

    items = list(sample_inventory_state.items.values())
    eoq = adapter.compute_eoq(items[0])
    assert eoq > 0
    rop_map = adapter.optimize_reorder_points(items[:2])
    assert len(rop_map) == 2
    assert "recommended_reorder_point" in rop_map[items[0].item_id]
