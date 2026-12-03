"""Quality control domain models for StockScenario."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, computed_field

BatchStatus = Literal["pending", "passed", "failed", "quarantined"]


class QualityBatch(BaseModel):
    """Represents a production or receiving lot undergoing quality inspection."""

    batch_id: str
    product_id: str
    quantity: float
    defect_quantity: float = 0.0
    inspection_date: float = 0.0
    inspector_id: str = "QC-001"
    status: BatchStatus = "pending"
    failure_reasons: list[str] = Field(default_factory=list)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def defect_rate(self) -> float:
        """Compute fraction of defective units in the batch."""
        if self.quantity <= 0:
            return 0.0
        return round(self.defect_quantity / self.quantity, 4)
