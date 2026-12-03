"""Tests for WorkflowDependencies and ImpactAnalyzer."""

from __future__ import annotations

import pytest

from stockscenario.core.engine import ScenarioEngine
from stockscenario.core.events import ScenarioEvent
from stockscenario.core.results import ScenarioResult
from stockscenario.workflows import ImpactAnalyzer, WorkflowDependencies


@pytest.fixture
def multi_module_results() -> list[ScenarioResult]:
    engine = ScenarioEngine()
    return engine.run_all()


@pytest.mark.parametrize(
    ("source", "expected_targets"),
    [
        ("inventory", ["production", "quality"]),
        ("supplier", ["inventory", "production"]),
        ("production", ["quality", "inventory"]),
        ("quality", ["inventory", "production"]),
        ("unknown", []),
    ],
)
def test_workflow_dependencies_affected_modules(
    source: str,
    expected_targets: list[str],
) -> None:
    assert WorkflowDependencies.get_affected_modules(source) == expected_targets


def test_workflow_dependencies_severity_and_graph() -> None:
    assert WorkflowDependencies.get_cascade_severity("supplier", "inventory") == 0.90
    assert WorkflowDependencies.get_cascade_severity("inventory", "inventory") == 1.0
    assert WorkflowDependencies.get_cascade_severity("supplier", "quality") > 0.0
    assert WorkflowDependencies.get_cascade_severity("unknown", "inventory") == 0.0

    graph = WorkflowDependencies.build_dependency_graph()
    assert set(graph.keys()) == {"inventory", "supplier", "production", "quality"}
    assert "weights" in graph["inventory"]


def test_impact_analyzer_with_empty_results() -> None:
    analyzer = ImpactAnalyzer()
    analysis = analyzer.analyze([])
    assert analysis["risk_score"] == 0.0
    assert analysis["total_financial_impact"] == 0.0
    assert analysis["critical_path"] == []
    assert analyzer.compute_risk_score([]) == 0.0
    assert analyzer.identify_critical_path([]) == []


def test_impact_analyzer_full_run(multi_module_results: list[ScenarioResult]) -> None:
    analyzer = ImpactAnalyzer()
    analysis = analyzer.analyze(multi_module_results)

    assert 0.0 < analysis["risk_score"] <= 100.0
    assert analysis["risk_level"] in {"low", "medium", "high", "critical"}
    assert analysis["total_financial_impact"] > 0.0
    assert analysis["recovery_time_estimate_days"] > 0.0
    assert len(analysis["critical_path"]) >= 1
    assert len(analysis["recommendations"]) >= 1
    assert set(analysis["cross_module_impact"].keys()) >= {
        "inventory",
        "supplier",
        "production",
        "quality",
    }


def test_impact_analyzer_critical_path_direction() -> None:
    res = ScenarioResult(
        scenario_name="sup_shock",
        module="supplier",
        status="failure",
        events=[
            ScenarioEvent(
                event_type="supplier_delay",
                module="supplier",
                severity="critical",
                timestamp=1.0,
                cascades_to=["inventory"],
            ),
            ScenarioEvent(
                event_type="inv_shortage",
                module="inventory",
                severity="high",
                timestamp=2.0,
                cascades_to=["production"],
            ),
        ],
        metrics={"financial_impact": 50000.0},
    )
    analyzer = ImpactAnalyzer()
    path = analyzer.identify_critical_path([res])
    assert path[0] == "supplier"
    assert "inventory" in path
