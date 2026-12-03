"""Configuration settings for StockScenario simulations."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Settings(BaseModel):
    """Global configuration settings for StockScenario engine and simulations."""

    model_config = ConfigDict(validate_assignment=True)

    simulation_days: int = Field(default=30, ge=1, description="Number of days to simulate.")
    random_seed: int = Field(default=42, description="Random seed for reproducible scenarios.")
    currency: str = Field(default="USD", description="Reporting currency code.")
    time_unit: str = Field(default="days", description="Simulation time unit.")
    log_level: str = Field(default="INFO", description="Logging verbosity level.")
    output_dir: str = Field(
        default="./stockscenario_output",
        description="Directory for exporting reports and results.",
    )
    enable_cross_module_impact: bool = Field(
        default=True,
        description="Whether to evaluate cross-module cascading impacts.",
    )
    max_scenarios_per_run: int = Field(
        default=100,
        ge=1,
        description="Maximum number of scenarios allowed in a single batch run.",
    )

    @field_validator("log_level")
    @classmethod
    def _validate_log_level(cls, value: str) -> str:
        normalized = value.upper().strip()
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if normalized not in allowed:
            raise ValueError(f"log_level must be one of {sorted(allowed)}, got '{value}'")
        return normalized
