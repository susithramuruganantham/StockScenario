"""Result models for StockScenario simulations."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from stockscenario.core.events import ScenarioEvent

ResultStatus = Literal["success", "failure", "warning"]


class ScenarioResult(BaseModel):
    """Encapsulates the full outcome of executing an ERP disruption scenario."""

    scenario_name: str
    module: str
    status: ResultStatus
    events: list[ScenarioEvent] = Field(default_factory=list)
    metrics: dict[str, Any] = Field(default_factory=dict)
    violations: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    execution_time_ms: float = 0.0
    simulation_days: int = 30

    def summary(self) -> dict[str, Any]:
        """Return a concise summary dictionary of the scenario execution."""
        return {
            "scenario_name": self.scenario_name,
            "module": self.module,
            "status": self.status,
            "simulation_days": self.simulation_days,
            "execution_time_ms": round(self.execution_time_ms, 3),
            "event_count": len(self.events),
            "critical_event_count": len(self.critical_events()),
            "violation_count": len(self.violations),
            "recommendation_count": len(self.recommendations),
            "metrics": dict(self.metrics),
        }

    def to_dict(self) -> dict[str, Any]:
        """Serialize the full ScenarioResult into a plain Python dictionary."""
        return self.model_dump()

    def critical_events(self) -> list[ScenarioEvent]:
        """Return all events with severity level 'critical'."""
        return [event for event in self.events if event.severity == "critical"]
