"""Production domain models for StockScenario."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

OrderStatus = Literal["planned", "in_progress", "completed", "delayed", "cancelled"]


class ProductionOrder(BaseModel):
    """Represents a manufacturing work order on the shop floor."""

    order_id: str
    product_id: str
    quantity: float
    start_date: float = 0.0
    end_date: float = 5.0
    status: OrderStatus = "planned"
    machine_id: str = "M-001"
    operator_id: str = "OP-001"
    input_materials: dict[str, float] = Field(default_factory=dict)
    actual_output: float = 0.0
    defect_rate: float = 0.0


class Machine(BaseModel):
    """Represents a production machine or work center."""

    machine_id: str
    name: str
    capacity_per_day: float = 100.0
    availability: float = 0.95
    maintenance_schedule: list[dict[str, Any]] = Field(default_factory=list)
    failure_rate: float = 0.02
