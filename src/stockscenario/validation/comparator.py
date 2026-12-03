"""Comparison and ranking utilities for scenario simulation results."""

from __future__ import annotations

from typing import Any

from stockscenario.core.results import ScenarioResult
from stockscenario.workflows.impact_analyzer import ImpactAnalyzer


class ScenarioComparator:
    """Compares scenario outcomes, diffs metrics, and ranks disruption severity."""

    def __init__(self) -> None:
        self._analyzer = ImpactAnalyzer()

    def compare(self, baseline: ScenarioResult, scenario: ScenarioResult) -> dict[str, Any]:
        """Compare a scenario result against a baseline result."""
        metrics_diff = self.diff_metrics(baseline.metrics, scenario.metrics)
        event_diff = len(scenario.events) - len(baseline.events)
        critical_diff = len(scenario.critical_events()) - len(baseline.critical_events())
        violation_diff = len(scenario.violations) - len(baseline.violations)

        baseline_risk = self._analyzer.compute_risk_score([baseline])
        scenario_risk = self._analyzer.compute_risk_score([scenario])

        regression_detected = (
            scenario_risk > baseline_risk
            or critical_diff > 0
            or violation_diff > 0
            or (baseline.status == "success" and scenario.status in {"warning", "failure"})
        )

        return {
            "baseline_name": baseline.scenario_name,
            "scenario_name": scenario.scenario_name,
            "status_change": f"{baseline.status} -> {scenario.status}",
            "baseline_risk_score": baseline_risk,
            "scenario_risk_score": scenario_risk,
            "risk_score_diff": round(scenario_risk - baseline_risk, 2),
            "event_count_diff": event_diff,
            "critical_event_diff": critical_diff,
            "violation_diff": violation_diff,
            "metrics_diff": metrics_diff,
            "regression_detected": regression_detected,
        }

    def diff_metrics(
        self,
        a: dict[str, Any],
        b: dict[str, Any],
    ) -> dict[str, dict[str, Any]]:
        """Compute per-metric differences between metric dictionary a (baseline) and b."""
        diff: dict[str, dict[str, Any]] = {}
        all_keys = sorted(set(a.keys()) | set(b.keys()))

        for key in all_keys:
            val_a = a.get(key)
            val_b = b.get(key)

            if (
                isinstance(val_a, (int, float))
                and not isinstance(val_a, bool)
                and isinstance(val_b, (int, float))
                and not isinstance(val_b, bool)
            ):
                num_a = float(val_a)
                num_b = float(val_b)
                delta = round(num_b - num_a, 4)
                pct_change = (
                    round(((num_b - num_a) / abs(num_a)) * 100.0, 2)
                    if num_a != 0
                    else (None if num_b == 0 else float("inf"))
                )
                diff[key] = {
                    "baseline": val_a,
                    "scenario": val_b,
                    "delta": delta,
                    "pct_change": pct_change,
                }
            else:
                diff[key] = {
                    "baseline": val_a,
                    "scenario": val_b,
                    "changed": val_a != val_b,
                }
        return diff

    def rank_scenarios(
        self,
        results: list[ScenarioResult],
        by: str = "risk_score",
    ) -> list[ScenarioResult]:
        """Sort scenarios descending by risk_score, event count, violations, or a metric key."""
        if not results:
            return []

        def sort_key(result: ScenarioResult) -> float:
            if by == "risk_score":
                return self._analyzer.compute_risk_score([result])
            if by in ("events", "event_count"):
                return float(len(result.events))
            if by in ("critical_events", "critical"):
                return float(len(result.critical_events()))
            if by == "violations":
                return float(len(result.violations))
            if by == "execution_time_ms":
                return float(result.execution_time_ms)
            metric_val = result.metrics.get(by, 0.0)
            if isinstance(metric_val, (int, float)) and not isinstance(metric_val, bool):
                return float(metric_val)
            return 0.0

        return sorted(results, key=sort_key, reverse=True)

    def find_worst_case(self, results: list[ScenarioResult]) -> ScenarioResult:
        """Return the highest-risk scenario result from a non-empty list."""
        if not results:
            raise ValueError("Cannot find worst case from an empty list of ScenarioResults.")
        return self.rank_scenarios(results, by="risk_score")[0]
