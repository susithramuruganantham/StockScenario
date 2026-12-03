"""Supplier domain models for StockScenario."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class Supplier(BaseModel):
    """Represents an external vendor supplying materials or components."""

    supplier_id: str
    name: str
    location: str = "Unknown"
    reliability_score: float = 0.95
    avg_lead_time_days: int = 7
    lead_time_variance_days: int = 2
    min_order_quantity: float = 10.0
    payment_terms_days: int = 30
    active_orders: list[dict[str, Any]] = Field(default_factory=list)
    disruption_history: list[dict[str, Any]] = Field(default_factory=list)

    @property
    def risk_level(self) -> str:
        """Classify supplier risk as 'low', 'medium', 'high', or 'critical'."""
        disruptions = len(self.disruption_history)
        if self.reliability_score < 0.5 or disruptions >= 5:
            return "critical"
        if self.reliability_score < 0.7 or disruptions >= 3:
            return "high"
        if self.reliability_score < 0.85 or self.lead_time_variance_days > 5 or disruptions >= 1:
            return "medium"
        return "low"
