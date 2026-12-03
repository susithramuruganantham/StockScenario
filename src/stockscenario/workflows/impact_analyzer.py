"""Cross-module impact analyzer for scenario simulation results."""

from __future__ import annotations

from typing import Any

from stockscenario.core.results import ScenarioResult
from stockscenario.workflows.dependencies import WorkflowDependencies

_SEVERITY_WEIGHTS: dict[str, float] = {
    "low": 5.0,
    "medium": 15.0,
    "high": 30.0,
    "critical": 45.0,
}

_PRIMARY_FINANCIAL_KEYS: tuple[str, ...] = (
    "total_financial_impact",
    "financial_impact",
    "total_additional_cost",
    "cost_premium",
    "repair_cost_estimate",
    "claim_value",
)


class ImpactAnalyzer:
    """Analyzes cross-module ripple effects, financial exposure, and overall ERP risk."""

    def __init__(self, dependencies: type[WorkflowDependencies] = WorkflowDependencies) -> None:
        self.dependencies = dependencies

    @staticmethod
    def _extract_result_financial_impact(result: ScenarioResult) -> float:
        metrics = result.metrics
        for key in _PRIMARY_FINANCIAL_KEYS:
            val = metrics.get(key)
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                return float(val)

        # Fallback for scenarios that split costs across rework + scrap or similar keys
        total = 0.0
        for key in ("rework_cost", "scrap_value"):
            val = metrics.get(key)
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                total += float(val)
        return total

    @staticmethod
    def _extract_recovery_days(result: ScenarioResult) -> float:
        metrics = result.metrics
        for key in (
            "recovery_days",
            "production_impact_days",
            "quarantine_days",
            "avg_delay_days",
            "delay_days",
            "down_days",
        ):
            val = metrics.get(key)
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                return float(val)
        return 0.0

    def analyze(self, results: list[ScenarioResult]) -> dict[str, Any]:
        """Perform comprehensive cross-module impact analysis on scenario results."""
        if not results:
            return {
                "cross_module_impact": {},
                "total_financial_impact": 0.0,
                "critical_path": [],
                "recovery_time_estimate_days": 0.0,
                "risk_score": 0.0,
                "risk_level": "low",
                "total_events": 0,
                "critical_events": 0,
                "total_violations": 0,
                "recommendations": ["No scenario results provided for analysis."],
            }

        cross_module_impact: dict[str, dict[str, Any]] = {}
        for mod in self.dependencies.DEPENDENCY_MAP:
            cross_module_impact[mod] = {
                "direct_events": 0,
                "cascaded_events": 0,
                "cascaded_from": [],
                "severity_score": 0.0,
                "affected_items_count": 0,
            }

        total_financial_impact = 0.0
        max_recovery_days = 0.0
        total_events = 0
        critical_events = 0
        total_violations = 0

        for result in results:
            total_financial_impact += self._extract_result_financial_impact(result)
            max_recovery_days = max(max_recovery_days, self._extract_recovery_days(result))
            total_violations += len(result.violations)

            for event in result.events:
                total_events += 1
                if event.severity == "critical":
                    critical_events += 1

                mod = event.module.lower()
                if mod not in cross_module_impact:
                    cross_module_impact[mod] = {
                        "direct_events": 0,
                        "cascaded_events": 0,
                        "cascaded_from": [],
                        "severity_score": 0.0,
                        "affected_items_count": 0,
                    }

                weight = _SEVERITY_WEIGHTS.get(event.severity, 10.0)
                cross_module_impact[mod]["direct_events"] += 1
                cross_module_impact[mod]["severity_score"] = round(
                    cross_module_impact[mod]["severity_score"] + weight, 2
                )
                cross_module_impact[mod]["affected_items_count"] += len(event.affected_items)

                targets = event.cascades_to or self.dependencies.get_affected_modules(mod)
                for target in targets:
                    t_mod = target.lower()
                    if t_mod not in cross_module_impact:
                        cross_module_impact[t_mod] = {
                            "direct_events": 0,
                            "cascaded_events": 0,
                            "cascaded_from": [],
                            "severity_score": 0.0,
                            "affected_items_count": 0,
                        }
                    cascade_mult = self.dependencies.get_cascade_severity(mod, t_mod) or 0.5
                    cross_module_impact[t_mod]["cascaded_events"] += 1
                    cross_module_impact[t_mod]["severity_score"] = round(
                        cross_module_impact[t_mod]["severity_score"] + weight * cascade_mult,
                        2,
                    )
                    if mod not in cross_module_impact[t_mod]["cascaded_from"]:
                        cross_module_impact[t_mod]["cascaded_from"].append(mod)

        risk_score = self.compute_risk_score(results)
        critical_path = self.identify_critical_path(results)

        if risk_score >= 75:
            risk_level = "critical"
        elif risk_score >= 50:
            risk_level = "high"
        elif risk_score >= 25:
            risk_level = "medium"
        else:
            risk_level = "low"

        # Add slight cascade buffer to recovery estimate when multiple modules are impacted
        impacted_modules = sum(
            1
            for data in cross_module_impact.values()
            if data["direct_events"] > 0 or data["cascaded_events"] > 0
        )
        recovery_estimate = round(
            max_recovery_days * (1.0 + 0.1 * max(0, impacted_modules - 1)), 2
        )

        analysis: dict[str, Any] = {
            "cross_module_impact": cross_module_impact,
            "total_financial_impact": round(total_financial_impact, 2),
            "critical_path": critical_path,
            "recovery_time_estimate_days": recovery_estimate,
            "risk_score": risk_score,
            "risk_level": risk_level,
            "total_events": total_events,
            "critical_events": critical_events,
            "total_violations": total_violations,
        }
        analysis["recommendations"] = self.generate_recommendations(analysis)
        return analysis

    def compute_risk_score(self, results: list[ScenarioResult]) -> float:
        """Compute aggregate ERP risk score normalized between 0.0 and 100.0."""
        if not results:
            return 0.0

        scenario_scores: list[float] = []
        cascade_modules: set[str] = set()

        for result in results:
            score = 0.0
            if result.status == "failure":
                score += 25.0
            elif result.status == "warning":
                score += 12.0

            event_score = 0.0
            for event in result.events:
                event_score += _SEVERITY_WEIGHTS.get(event.severity, 10.0) * 0.6
                cascade_modules.add(event.module.lower())
                for target in event.cascades_to:
                    cascade_modules.add(target.lower())

            score += min(45.0, event_score)
            score += min(20.0, len(result.violations) * 6.0)

            financial = self._extract_result_financial_impact(result)
            if financial > 0:
                score += min(10.0, financial / 10000.0)

            scenario_scores.append(min(100.0, score))

        avg_score = sum(scenario_scores) / len(scenario_scores)
        max_score = max(scenario_scores)
        cascade_bonus = min(12.0, max(0, len(cascade_modules) - 1) * 3.0)

        combined = 0.6 * max_score + 0.4 * avg_score + cascade_bonus
        return round(max(0.0, min(100.0, combined)), 2)

    def identify_critical_path(self, results: list[ScenarioResult]) -> list[str]:
        """Identify the primary cascading failure path across ERP modules."""
        if not results:
            return []

        module_pressure: dict[str, float] = {}
        edges: dict[tuple[str, str], float] = {}

        for result in results:
            for event in result.events:
                src = event.module.lower()
                weight = _SEVERITY_WEIGHTS.get(event.severity, 10.0)
                module_pressure[src] = module_pressure.get(src, 0.0) + weight
                targets = event.cascades_to or self.dependencies.get_affected_modules(src)
                for dst in targets:
                    dst_l = dst.lower()
                    edge_w = weight * (self.dependencies.get_cascade_severity(src, dst_l) or 0.5)
                    edges[(src, dst_l)] = edges.get((src, dst_l), 0.0) + edge_w

        if not module_pressure:
            return [results[0].module.lower()]

        start_node = max(module_pressure.items(), key=lambda item: item[1])[0]
        path = [start_node]
        visited = {start_node}

        current = start_node
        while True:
            candidates = [
                (dst, weight)
                for (src, dst), weight in edges.items()
                if src == current and dst not in visited
            ]
            if not candidates:
                break
            next_node = max(candidates, key=lambda item: item[1])[0]
            path.append(next_node)
            visited.add(next_node)
            current = next_node

        return path

    def generate_recommendations(self, analysis: dict[str, Any]) -> list[str]:
        """Generate prioritized mitigation recommendations from an impact analysis."""
        recommendations: list[str] = []
        risk_score = float(analysis.get("risk_score", 0.0))
        financial = float(analysis.get("total_financial_impact", 0.0))
        critical_path = analysis.get("critical_path", [])
        cross_impact = analysis.get("cross_module_impact", {})
        violations = int(analysis.get("total_violations", 0))

        if risk_score >= 70:
            recommendations.append(
                "Activate executive disruption response protocol and establish daily cross-functional war-room reviews."
            )
        elif risk_score >= 40:
            recommendations.append(
                "Increase buffer stock and supplier monitoring frequency for high-exposure ERP modules."
            )

        if financial >= 25000:
            recommendations.append(
                f"Review financial contingency reserves (estimated exposure: {financial:,.2f})."
            )

        if len(critical_path) >= 2:
            chain = " -> ".join(critical_path)
            recommendations.append(
                f"Break primary cascade chain ({chain}) by adding decoupling buffers between modules."
            )

        for module_name, details in cross_impact.items():
            if details.get("severity_score", 0) >= 40:
                if module_name == "inventory":
                    recommendations.append(
                        "Recalculate safety stock and reorder points using updated demand variability."
                    )
                elif module_name == "supplier":
                    recommendations.append(
                        "Qualify backup vendors and split PO allocations across multiple regions."
                    )
                elif module_name == "production":
                    recommendations.append(
                        "Schedule preventive maintenance and build overflow routing across secondary machines."
                    )
                elif module_name == "quality":
                    recommendations.append(
                        "Enforce incoming material inspection gates and automated SPC defect alerts."
                    )

        if violations > 0:
            recommendations.append(
                f"Resolve {violations} ERP data/policy validation violation(s) before committing production plans."
            )

        if not recommendations:
            recommendations.append(
                "System resilience is within nominal bounds; continue periodic scenario stress-testing."
            )

        # Deduplicate while preserving order
        return list(dict.fromkeys(recommendations))
