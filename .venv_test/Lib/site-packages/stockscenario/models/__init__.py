"""Domain models and sample ERP state factory for StockScenario."""

from __future__ import annotations

import copy
import random
from typing import Any

from stockscenario.models.inventory import InventoryItem, InventoryState
from stockscenario.models.production import Machine, ProductionOrder
from stockscenario.models.quality import QualityBatch
from stockscenario.models.supplier import Supplier


def create_default_state(seed: int = 42) -> dict[str, Any]:
    """Create a realistic, interconnected baseline ERP state for simulations."""
    rng = random.Random(seed)
    _ = rng.random()  # keep deterministic RNG stream initialized

    items = {
        "ITEM-001": InventoryItem(
            item_id="ITEM-001",
            name="Steel Sheet 2mm",
            sku="STL-200",
            quantity_on_hand=250.0,
            reorder_point=120.0,
            reorder_quantity=300.0,
            unit_cost=45.0,
            lead_time_days=5,
            supplier_ids=["SUP-001", "SUP-002"],
            warehouse_location="WH-NORTH",
            demand_rate=25.0,
            safety_stock=60.0,
        ),
        "ITEM-002": InventoryItem(
            item_id="ITEM-002",
            name="Precision Bearing X4",
            sku="BRG-X40",
            quantity_on_hand=180.0,
            reorder_point=100.0,
            reorder_quantity=250.0,
            unit_cost=32.5,
            lead_time_days=7,
            supplier_ids=["SUP-001", "SUP-003"],
            warehouse_location="WH-NORTH",
            demand_rate=18.0,
            safety_stock=50.0,
        ),
        "ITEM-003": InventoryItem(
            item_id="ITEM-003",
            name="Control Circuit PCB",
            sku="PCB-900",
            quantity_on_hand=95.0,
            reorder_point=80.0,
            reorder_quantity=200.0,
            unit_cost=120.0,
            lead_time_days=10,
            supplier_ids=["SUP-002", "SUP-004"],
            warehouse_location="WH-EAST",
            demand_rate=12.0,
            safety_stock=40.0,
        ),
        "ITEM-004": InventoryItem(
            item_id="ITEM-004",
            name="Hydraulic Valve Assembly",
            sku="HYD-510",
            quantity_on_hand=140.0,
            reorder_point=60.0,
            reorder_quantity=150.0,
            unit_cost=85.0,
            lead_time_days=6,
            supplier_ids=["SUP-003"],
            warehouse_location="WH-SOUTH",
            demand_rate=10.0,
            safety_stock=30.0,
        ),
        "ITEM-005": InventoryItem(
            item_id="ITEM-005",
            name="Industrial Servo Motor",
            sku="SRV-770",
            quantity_on_hand=70.0,
            reorder_point=45.0,
            reorder_quantity=100.0,
            unit_cost=260.0,
            lead_time_days=12,
            supplier_ids=["SUP-004", "SUP-002"],
            warehouse_location="WH-EAST",
            demand_rate=6.0,
            safety_stock=20.0,
        ),
        "ITEM-006": InventoryItem(
            item_id="ITEM-006",
            name="Packaging Crate Standard",
            sku="PKG-100",
            quantity_on_hand=500.0,
            reorder_point=200.0,
            reorder_quantity=400.0,
            unit_cost=12.0,
            lead_time_days=3,
            supplier_ids=["SUP-001"],
            warehouse_location="WH-MAIN",
            demand_rate=30.0,
            safety_stock=80.0,
        ),
    }

    suppliers = [
        Supplier(
            supplier_id="SUP-001",
            name="Apex Metals & Hardware",
            location="Chicago, IL",
            reliability_score=0.94,
            avg_lead_time_days=5,
            lead_time_variance_days=1,
            min_order_quantity=50.0,
            payment_terms_days=30,
            active_orders=[
                {
                    "order_id": "PO-SUP-01",
                    "item_id": "ITEM-001",
                    "quantity": 300.0,
                    "unit_cost": 45.0,
                    "expected_day": 5,
                },
                {
                    "order_id": "PO-SUP-02",
                    "item_id": "ITEM-002",
                    "quantity": 250.0,
                    "unit_cost": 32.5,
                    "expected_day": 7,
                },
            ],
            disruption_history=[],
        ),
        Supplier(
            supplier_id="SUP-002",
            name="Pacific MicroComponents",
            location="San Jose, CA",
            reliability_score=0.82,
            avg_lead_time_days=9,
            lead_time_variance_days=3,
            min_order_quantity=25.0,
            payment_terms_days=45,
            active_orders=[
                {
                    "order_id": "PO-SUP-03",
                    "item_id": "ITEM-003",
                    "quantity": 200.0,
                    "unit_cost": 120.0,
                    "expected_day": 10,
                },
            ],
            disruption_history=[{"day": -45, "type": "customs_hold", "delay_days": 3}],
        ),
        Supplier(
            supplier_id="SUP-003",
            name="EuroHydraulics GmbH",
            location="Stuttgart, DE",
            reliability_score=0.89,
            avg_lead_time_days=7,
            lead_time_variance_days=2,
            min_order_quantity=20.0,
            payment_terms_days=30,
            active_orders=[
                {
                    "order_id": "PO-SUP-04",
                    "item_id": "ITEM-004",
                    "quantity": 150.0,
                    "unit_cost": 85.0,
                    "expected_day": 6,
                },
            ],
            disruption_history=[],
        ),
        Supplier(
            supplier_id="SUP-004",
            name="Voltaic Drives Corp",
            location="Osaka, JP",
            reliability_score=0.68,
            avg_lead_time_days=12,
            lead_time_variance_days=5,
            min_order_quantity=15.0,
            payment_terms_days=60,
            active_orders=[
                {
                    "order_id": "PO-SUP-05",
                    "item_id": "ITEM-005",
                    "quantity": 100.0,
                    "unit_cost": 260.0,
                    "expected_day": 12,
                },
            ],
            disruption_history=[
                {"day": -60, "type": "port_congestion", "delay_days": 6},
                {"day": -30, "type": "component_shortage", "delay_days": 4},
                {"day": -10, "type": "shipping_delay", "delay_days": 3},
            ],
        ),
    ]

    machines = [
        Machine(
            machine_id="M-001",
            name="CNC Milling Center Alpha",
            capacity_per_day=120.0,
            availability=0.95,
            maintenance_schedule=[{"day": 15, "duration_days": 1, "type": "preventive"}],
            failure_rate=0.02,
        ),
        Machine(
            machine_id="M-002",
            name="Automated Assembly Line B",
            capacity_per_day=150.0,
            availability=0.92,
            maintenance_schedule=[{"day": 20, "duration_days": 1, "type": "preventive"}],
            failure_rate=0.03,
        ),
        Machine(
            machine_id="M-003",
            name="Precision Coating & Cure Booth",
            capacity_per_day=90.0,
            availability=0.97,
            maintenance_schedule=[{"day": 25, "duration_days": 1, "type": "calibration"}],
            failure_rate=0.015,
        ),
    ]

    production_orders = [
        ProductionOrder(
            order_id="PRD-101",
            product_id="PROD-A",
            quantity=120.0,
            start_date=1.0,
            end_date=6.0,
            status="in_progress",
            machine_id="M-001",
            operator_id="OP-01",
            input_materials={"ITEM-001": 120.0, "ITEM-002": 60.0},
            actual_output=40.0,
            defect_rate=0.015,
        ),
        ProductionOrder(
            order_id="PRD-102",
            product_id="PROD-B",
            quantity=80.0,
            start_date=2.0,
            end_date=9.0,
            status="planned",
            machine_id="M-002",
            operator_id="OP-02",
            input_materials={"ITEM-003": 80.0, "ITEM-005": 40.0},
            actual_output=0.0,
            defect_rate=0.02,
        ),
        ProductionOrder(
            order_id="PRD-103",
            product_id="PROD-C",
            quantity=100.0,
            start_date=4.0,
            end_date=12.0,
            status="planned",
            machine_id="M-002",
            operator_id="OP-03",
            input_materials={"ITEM-002": 100.0, "ITEM-004": 50.0},
            actual_output=0.0,
            defect_rate=0.01,
        ),
        ProductionOrder(
            order_id="PRD-104",
            product_id="PROD-D",
            quantity=150.0,
            start_date=3.0,
            end_date=10.0,
            status="in_progress",
            machine_id="M-003",
            operator_id="OP-04",
            input_materials={"ITEM-001": 75.0, "ITEM-006": 150.0},
            actual_output=50.0,
            defect_rate=0.018,
        ),
        ProductionOrder(
            order_id="PRD-105",
            product_id="PROD-E",
            quantity=60.0,
            start_date=8.0,
            end_date=15.0,
            status="planned",
            machine_id="M-001",
            operator_id="OP-01",
            input_materials={"ITEM-004": 60.0, "ITEM-005": 30.0},
            actual_output=0.0,
            defect_rate=0.01,
        ),
    ]

    quality_batches = [
        QualityBatch(
            batch_id="QB-201",
            product_id="ITEM-001",
            quantity=200.0,
            defect_quantity=2.0,
            inspection_date=2.0,
            inspector_id="QC-01",
            status="passed",
            failure_reasons=[],
        ),
        QualityBatch(
            batch_id="QB-202",
            product_id="ITEM-003",
            quantity=120.0,
            defect_quantity=3.0,
            inspection_date=4.0,
            inspector_id="QC-02",
            status="pending",
            failure_reasons=[],
        ),
        QualityBatch(
            batch_id="QB-203",
            product_id="ITEM-002",
            quantity=150.0,
            defect_quantity=2.0,
            inspection_date=5.0,
            inspector_id="QC-01",
            status="pending",
            failure_reasons=[],
        ),
        QualityBatch(
            batch_id="QB-204",
            product_id="ITEM-005",
            quantity=80.0,
            defect_quantity=1.0,
            inspection_date=6.0,
            inspector_id="QC-03",
            status="pending",
            failure_reasons=[],
        ),
    ]

    return {
        "inventory": InventoryState(items=items),
        "suppliers": suppliers,
        "machines": machines,
        "production_orders": production_orders,
        "quality_batches": quality_batches,
    }


def normalize_erp_state(state: Any = None, seed: int = 42) -> dict[str, Any]:
    """Normalize caller-provided state into a complete, isolated ERP state dictionary."""
    base = create_default_state(seed=seed)
    if state is None:
        return base

    if isinstance(state, InventoryState):
        base["inventory"] = copy.deepcopy(state)
        return base

    if isinstance(state, Supplier):
        base["suppliers"] = [copy.deepcopy(state)]
        return base

    if isinstance(state, ProductionOrder):
        base["production_orders"] = [copy.deepcopy(state)]
        return base

    if isinstance(state, Machine):
        base["machines"] = [copy.deepcopy(state)]
        return base

    if isinstance(state, QualityBatch):
        base["quality_batches"] = [copy.deepcopy(state)]
        return base

    if isinstance(state, dict):
        cloned = copy.deepcopy(state)
        for key in ("inventory", "suppliers", "machines", "production_orders", "quality_batches"):
            if key in cloned and cloned[key] is not None:
                base[key] = cloned[key]
        return base

    return base


__all__ = [
    "InventoryItem",
    "InventoryState",
    "Machine",
    "ProductionOrder",
    "QualityBatch",
    "Supplier",
    "create_default_state",
    "normalize_erp_state",
]
