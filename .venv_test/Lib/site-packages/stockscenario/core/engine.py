"""Core scenario execution engine for StockScenario."""

from __future__ import annotations

import inspect
from typing import Any

from stockscenario.config import Settings
from stockscenario.core.registry import ScenarioRegistry
from stockscenario.core.results import ScenarioResult
from stockscenario.scenarios import ALL_SCENARIO_CLASSES
from stockscenario.validation.rules import ValidationRules
from stockscenario.workflows.impact_analyzer import ImpactAnalyzer


class ScenarioEngine:
    """Orchestrates scenario registration, execution, validation, and impact analysis."""

    def __init__(self, config: Settings | None = None) -> None:
        self.config: Settings = config or Settings()
        self._registry: ScenarioRegistry = ScenarioRegistry()
        self._impact_analyzer: ImpactAnalyzer = ImpactAnalyzer()
        self._validation_rules: ValidationRules = ValidationRules()
        self._register_builtin_scenarios()

    def _register_builtin_scenarios(self) -> None:
        for scenario_cls in ALL_SCENARIO_CLASSES:
            self.register_scenario(scenario_cls)

    def register_scenario(
        self,
        scenario: Any,
        name: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Register a custom or built-in scenario class or instance."""
        resolved_name = name or getattr(scenario, "name", None)
        if not resolved_name:
            if inspect.isclass(scenario):
                resolved_name = scenario.__name__
            else:
                resolved_name = type(scenario).__name__
        self._registry.register(str(resolved_name), scenario, metadata=metadata)

    def get_registry(self) -> ScenarioRegistry:
        """Return the internal ScenarioRegistry instance."""
        return self._registry

    def run(self, scenario_name: str, **kwargs: Any) -> ScenarioResult:
        """Execute a registered scenario by name and return a validated ScenarioResult."""
        target = self._registry.get(scenario_name)
        scenario_instance: Any = target() if inspect.isclass(target) else target

        state = kwargs.pop("state", None)
        run_config = kwargs.pop("config", None) or self.config
        if isinstance(run_config, dict):
            run_config = Settings(**run_config)

        result: ScenarioResult = scenario_instance.run(
            state=state,
            config=run_config,
            **kwargs,
        )

        structural_issues = self._validation_rules.validate_scenario_result(result)
        if structural_issues:
            result.violations.extend(structural_issues)
            if result.status == "success":
                result.status = "warning"

        return result

    def run_all(self, **kwargs: Any) -> list[ScenarioResult]:
        """Run all currently registered scenarios and return their results."""
        names = [entry["name"] for entry in self._registry.list_all()]
        return self.run_batch(names, **kwargs)

    def run_batch(self, scenario_names: list[str], **kwargs: Any) -> list[ScenarioResult]:
        """Execute a specified list of scenarios sequentially."""
        if len(scenario_names) > self.config.max_scenarios_per_run:
            raise ValueError(
                f"Requested batch size ({len(scenario_names)}) exceeds "
                f"max_scenarios_per_run ({self.config.max_scenarios_per_run})."
            )

        results: list[ScenarioResult] = []
        for name in scenario_names:
            results.append(self.run(name, **dict(kwargs)))
        return results

    def analyze_impact(self, results: list[ScenarioResult]) -> dict[str, Any]:
        """Run cross-module impact analysis across a collection of scenario results."""
        return self._impact_analyzer.analyze(results)
