"""Event models for capturing discrete ERP disruption events."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field

SeverityLevel = Literal["low", "medium", "high", "critical"]


class ScenarioEvent(BaseModel):
    """Represents a single discrete event generated during a scenario simulation."""

    event_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    event_type: str
    module: str
    severity: SeverityLevel
    timestamp: float = 0.0
    affected_items: list[str] = Field(default_factory=list)
    impact_data: dict[str, Any] = Field(default_factory=dict)
    cascades_to: list[str] = Field(default_factory=list)
    description: str = ""
