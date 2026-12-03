"""Inventory domain models for StockScenario."""

from __future__ import annotations

from pydantic import BaseModel, Field, computed_field, field_validator


class InventoryItem(BaseModel):
    """Represents a stock-keeping unit tracked in ERP inventory."""

    item_id: str
    name: str
    sku: str
    quantity_on_hand: float
    reorder_point: float
    reorder_quantity: float
    unit_cost: float
    lead_time_days: int
    supplier_ids: list[str] = Field(default_factory=list)
    warehouse_location: str = "MAIN"
    demand_rate: float = 0.0
    safety_stock: float = 0.0

    @field_validator("quantity_on_hand")
    @classmethod
    def _validate_quantity_on_hand(cls, value: float) -> float:
        if value < 0:
            raise ValueError(f"quantity_on_hand must be >= 0, got {value}")
        return value

    @property
    def is_below_reorder_point(self) -> bool:
        """Return True if current quantity on hand is strictly below reorder point."""
        return self.quantity_on_hand < self.reorder_point

    @property
    def days_of_supply(self) -> float:
        """Estimate remaining days of inventory at current daily demand rate."""
        if self.demand_rate <= 0:
            return float("inf")
        return round(self.quantity_on_hand / self.demand_rate, 2)

    @property
    def stockout_risk_score(self) -> float:
        """Compute normalized stockout risk score in [0.0, 1.0]."""
        if self.quantity_on_hand <= 0:
            return 1.0

        if self.demand_rate <= 0:
            if self.quantity_on_hand < self.reorder_point and self.reorder_point > 0:
                deficit_ratio = 1.0 - (self.quantity_on_hand / self.reorder_point)
                return round(max(0.1, min(0.6, 0.5 * deficit_ratio)), 4)
            return 0.0

        dos = self.quantity_on_hand / self.demand_rate
        lead_time = max(float(self.lead_time_days), 1.0)
        ratio = dos / lead_time
        score = 1.0 / (1.0 + (ratio ** 1.5))

        if self.quantity_on_hand < self.safety_stock:
            score = max(score, 0.65)
        elif self.is_below_reorder_point:
            score = max(score, 0.4)

        return round(max(0.0, min(1.0, float(score))), 4)


class InventoryState(BaseModel):
    """Aggregate snapshot of all inventory items across warehouses."""

    items: dict[str, InventoryItem] = Field(default_factory=dict)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def total_value(self) -> float:
        """Compute total monetary value of on-hand inventory."""
        return round(
            sum(item.quantity_on_hand * item.unit_cost for item in self.items.values()),
            2,
        )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def stockout_items(self) -> list[str]:
        """List item IDs that currently have zero inventory on hand."""
        return [
            item_id
            for item_id, item in self.items.items()
            if item.quantity_on_hand <= 0
        ]
