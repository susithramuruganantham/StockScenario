"""End-to-end cross-module integration and audit tests for StockScenario."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from stockscenario import (
    Exporter,
    ImpactAnalyzer,
    ScenarioComparator,
    ScenarioEngine,
    ScenarioResult,
    Settings,
    ValidationRules,
)
from stockscenario.models import (
    InventoryItem,
    InventoryState,
    Machine,
    ProductionOrder,
    QualityBatch,
    Supplier,
    create_default_state,
)


@pytest.fixture
def realistic_erp_state() -> dict:
    """Build a tightly coupled custom ERP state spanning all 4 modules."""
    items = {
        "RAW-AL": InventoryItem(
            item_id="RAW-AL",
            name="Aluminum Billet 6061",
            sku="ALU-6061",
            quantity_on_hand=120.0,
            reorder_point=100.0,
            reorder_quantity=200.0,
            unit_cost=40.0,
            lead_time_days=4,
            supplier_ids=["SUP-ALPHA"],
            warehouse_location="WH-1",
            demand_rate=25.0,  # 4.8 days of stock on hand
            safety_stock=50.0,
        ),
        "RAW-CP": InventoryItem(
            item_id="RAW-CP",
            name="Copper Coil Winding",
            sku="COP-220",
            quantity_on_hand=300.0,
            reorder_point=120.0,
            reorder_quantity=250.0,
            unit_cost=55.0,
            lead_time_days=6,
            supplier_ids=["SUP-BETA"],
            warehouse_location="WH-1",
            demand_rate=15.0,
            safety_stock=45.0,
        ),
    }
    suppliers = [
        Supplier(
            supplier_id="SUP-ALPHA",
            name="Alpha Alloys Inc",
            location="Pittsburgh, PA",
            reliability_score=0.90,
            avg_lead_time_days=4,
            lead_time_variance_days=1,
            min_order_quantity=50.0,
            active_orders=[
                {
                    "order_id": "PO-A1",
                    "item_id": "RAW-AL",
                    "quantity": 200.0,
                    "unit_cost": 40.0,
                    "expected_day": 4,
                }
            ],
        ),
        Supplier(
            supplier_id="SUP-BETA",
            name="Beta Conductors Ltd",
            location="Austin, TX",
            reliability_score=0.86,
            avg_lead_time_days=6,
            lead_time_variance_days=2,
            min_order_quantity=40.0,
            active_orders=[
                {
                    "order_id": "PO-B1",
                    "item_id": "RAW-CP",
                    "quantity": 250.0,
                    "unit_cost": 55.0,
                    "expected_day": 6,
                }
            ],
        ),
    ]
    machines = [
        Machine(
            machine_id="CNC-10",
            name="5-Axis CNC Mill",
            capacity_per_day=100.0,
            availability=0.95,
            failure_rate=0.02,
        ),
        Machine(
            machine_id="ASM-20",
            name="Coil Assembly Press",
            capacity_per_day=120.0,
            availability=0.94,
            failure_rate=0.02,
        ),
    ]
    production_orders = [
        ProductionOrder(
            order_id="WO-501",
            product_id="FG-MOTOR",
            quantity=100.0,
            start_date=1.0,
            end_date=6.0,
            status="in_progress",
            machine_id="CNC-10",
            input_materials={"RAW-AL": 100.0},
            defect_rate=0.01,
        ),
        ProductionOrder(
            order_id="WO-502",
            product_id="FG-STATOR",
            quantity=120.0,
            start_date=2.0,
            end_date=8.0,
            status="planned",
            machine_id="ASM-20",
            input_materials={"RAW-AL": 50.0, "RAW-CP": 80.0},
            defect_rate=0.015,
        ),
    ]
    quality_batches = [
        QualityBatch(
            batch_id="LOT-901",
            product_id="RAW-AL",
            quantity=100.0,
            defect_quantity=1.0,
            inspection_date=1.0,
            status="pending",
        ),
        QualityBatch(
            batch_id="LOT-902",
            product_id="RAW-CP",
            quantity=100.0,
            defect_quantity=2.0,
            inspection_date=2.0,
            status="pending",
        ),
    ]
    return {
        "inventory": InventoryState(items=items),
        "suppliers": suppliers,
        "machines": machines,
        "production_orders": production_orders,
        "quality_batches": quality_batches,
    }


def test_supplier_delay_actually_depletes_inventory_and_delays_production(
    realistic_erp_state: dict,
) -> None:
    engine = ScenarioEngine(config=Settings(simulation_days=20, random_seed=42))

    # 10-day delay on SUP-ALPHA exceeds RAW-AL 4.8 days of on-hand supply (120 / 25)
    result = engine.run(
        "delivery_delay",
        state=realistic_erp_state,
        supplier_id="SUP-ALPHA",
        delay_days=10,
    )

    assert result.metrics["inventory_units_depleted"] == pytest.approx(120.0)
    assert result.metrics["inventory_stockouts_caused"] == 1
    assert result.metrics["remaining_inventory_total"] == 0.0
    assert result.metrics["production_impact_days"] == 10.0
    assert set(result.metrics["affected_order_ids"]) == {"WO-501", "WO-502"}

    event_modules = {ev.module for ev in result.events}
    assert {"supplier", "inventory", "production"}.issubset(event_modules)


def test_quality_rejection_reduces_usable_inventory_and_impacts_production(
    realistic_erp_state: dict,
) -> None:
    engine = ScenarioEngine(config=Settings(simulation_days=20, random_seed=42))

    # Reject LOT-901 (100 units of RAW-AL) with 40% rework -> 60 units scrapped
    # RAW-AL drops from 120.0 -> 60.0 (< WO-501 input_materials requirement of 100.0)
    result = engine.run(
        "batch_rejection",
        state=realistic_erp_state,
        batch_ids=["LOT-901"],
        defect_rate=0.18,
        rework_ratio=0.4,
    )

    assert result.metrics["usable_inventory_before"] == pytest.approx(120.0)
    assert result.metrics["usable_inventory_after"] == pytest.approx(60.0)
    assert result.metrics["inventory_reduction_units"] == pytest.approx(60.0)
    assert result.metrics["supply_gap"] == pytest.approx(60.0)

    event_types = {ev.event_type for ev in result.events}
    assert "quality_batch_rejection" in event_types
    assert "inventory_shortfall_from_scrap" in event_types
    assert "production_impact_from_quality_rejection" in event_types
    assert any("5%" in v or "defect_rate" in v for v in result.violations)


@pytest.mark.parametrize(
    ("scenario_name", "expected_source", "expected_downstream"),
    [
        ("stock_shortage", "inventory", {"production", "quality"}),
        ("demand_spike", "inventory", {"production", "quality"}),
        ("delivery_delay", "supplier", {"inventory", "production"}),
        ("order_cancellation", "supplier", {"inventory", "production"}),
        ("machine_failure", "production", {"inventory", "quality"}),
        ("production_delay", "production", {"inventory", "quality"}),
        ("damaged_goods", "quality", {"inventory", "production"}),
        ("batch_rejection", "quality", {"inventory", "production"}),
    ],
)
def test_event_propagation_across_all_connected_modules(
    realistic_erp_state: dict,
    scenario_name: str,
    expected_source: str,
    expected_downstream: set[str],
) -> None:
    engine = ScenarioEngine(config=Settings(simulation_days=20, random_seed=42))
    kwargs: dict = {}
    if scenario_name == "stock_shortage":
        kwargs["affected_item_ids"] = ["RAW-AL"]
    elif scenario_name == "demand_spike":
        kwargs["spike_multiplier"] = 4.0
    elif scenario_name == "delivery_delay":
        kwargs["delay_days"] = 8
    elif scenario_name == "damaged_goods":
        kwargs["damage_percent"] = 30.0
    elif scenario_name == "batch_rejection":
        kwargs["batch_ids"] = ["LOT-901"]
        kwargs["rework_ratio"] = 0.3

    result = engine.run(scenario_name, state=realistic_erp_state, **kwargs)
    emitted_modules = {ev.module for ev in result.events}
    assert expected_source in emitted_modules
    assert expected_downstream.issubset(emitted_modules)


def test_deterministic_simulation_across_all_eight_scenarios() -> None:
    cfg1 = Settings(simulation_days=25, random_seed=1234)
    cfg2 = Settings(simulation_days=25, random_seed=1234)

    res1 = ScenarioEngine(config=cfg1).run_all()
    res2 = ScenarioEngine(config=cfg2).run_all()

    assert len(res1) == len(res2) == 8
    for r1, r2 in zip(res1, res2):
        assert r1.scenario_name == r2.scenario_name
        assert r1.status == r2.status
        assert r1.metrics == r2.metrics
        assert r1.violations == r2.violations
        assert [
            (e.event_type, e.module, e.severity, e.timestamp, e.affected_items) for e in r1.events
        ] == [
            (e.event_type, e.module, e.severity, e.timestamp, e.affected_items) for e in r2.events
        ]

    # Different seeds should produce different selections on randomized shortage scenario
    s_a = ScenarioEngine(Settings(simulation_days=25, random_seed=1)).run(
        "stock_shortage", shortage_count=2
    )
    s_b = ScenarioEngine(Settings(simulation_days=25, random_seed=99)).run(
        "stock_shortage", shortage_count=2
    )
    assert s_a.metrics["affected_item_ids"] != s_b.metrics["affected_item_ids"]


def test_expected_vs_actual_comparison_and_business_rule_failures(
    realistic_erp_state: dict,
) -> None:
    engine = ScenarioEngine(config=Settings(simulation_days=20, random_seed=42))
    expected_baseline = engine.run(
        "delivery_delay",
        state=realistic_erp_state,
        supplier_id="SUP-ALPHA",
        delay_days=0,
    )
    actual_disruption = engine.run(
        "delivery_delay",
        state=realistic_erp_state,
        supplier_id="SUP-ALPHA",
        delay_days=10,
    )

    comparator = ScenarioComparator()
    diff = comparator.compare(expected_baseline, actual_disruption)
    assert diff["regression_detected"] is True
    assert diff["risk_score_diff"] > 0
    assert diff["metrics_diff"]["financial_impact"]["delta"] > 0
    assert diff["metrics_diff"]["inventory_units_depleted"]["delta"] > 0
    assert diff["metrics_diff"]["production_impact_days"]["delta"] == 10.0

    # Deliberate domain rule violations
    bad_inv = InventoryState(
        items={
            "BAD": InventoryItem.model_construct(
                item_id="BAD",
                name="Broken",
                sku="BRK-1",
                quantity_on_hand=-10.0,
                reorder_point=0.0,
                reorder_quantity=50.0,
                unit_cost=-5.0,
                lead_time_days=-1,
                supplier_ids=[],
                warehouse_location="WH",
                demand_rate=1.0,
                safety_stock=-2.0,
            )
        }
    )
    inv_violations = ValidationRules.validate_inventory(bad_inv)
    assert len(inv_violations) == 5

    bad_batch = QualityBatch(
        batch_id="QB-FAIL",
        product_id="RAW-AL",
        quantity=100.0,
        defect_quantity=8.0,
        status="passed",
    )
    q_violations = ValidationRules.validate_quality(bad_batch, previous_status="failed")
    assert len(q_violations) == 3


def test_csv_and_json_export_data_integrity(tmp_path: Path) -> None:
    engine = ScenarioEngine(config=Settings(simulation_days=15, random_seed=42))
    result = engine.run("batch_rejection", defect_rate=0.15)

    json_file = tmp_path / "batch_rejection.json"
    csv_file = tmp_path / "batch_rejection.csv"

    Exporter.to_json(result, str(json_file))
    Exporter.to_csv(result, str(csv_file))

    parsed_json = json.loads(json_file.read_text(encoding="utf-8"))
    roundtrip = ScenarioResult(**parsed_json)
    assert roundtrip.scenario_name == result.scenario_name
    assert roundtrip.metrics == result.metrics
    assert len(roundtrip.events) == len(result.events)
    assert roundtrip.violations == result.violations

    df = pd.read_csv(csv_file)
    metric_rows = df[df["record_type"] == "metric"]
    event_rows = df[df["record_type"] == "event"]
    assert set(metric_rows["key"]) == set(result.metrics.keys())
    assert len(event_rows) == len(result.events)
    assert set(event_rows["key"]) == {e.event_type for e in result.events}


def test_all_four_modules_and_impact_analyzer_integration() -> None:
    state = create_default_state(seed=42)
    assert len(state["inventory"].items) == 6
    assert len(state["suppliers"]) == 4
    assert len(state["machines"]) == 3
    assert len(state["production_orders"]) == 5
    assert len(state["quality_batches"]) == 4

    engine = ScenarioEngine(Settings(simulation_days=30, random_seed=42))
    results = engine.run_all()
    analysis = ImpactAnalyzer().analyze(results)

    assert len({r.module for r in results}) == 4
    assert analysis["total_financial_impact"] > 0
    assert analysis["risk_score"] > 0
    assert len(analysis["critical_path"]) >= 2
    assert len(analysis["recommendations"]) >= 2
