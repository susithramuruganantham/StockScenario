"""Cross-module workflow dependencies for ERP impact propagation."""

from __future__ import annotations

from typing import Any, ClassVar


class WorkflowDependencies:
    """Defines and queries cross-module ERP dependencies and cascade weights."""

    DEPENDENCY_MAP: ClassVar[dict[str, list[str]]] = {
        "inventory": ["production", "quality"],
        "supplier": ["inventory", "production"],
        "production": ["quality", "inventory"],
        "quality": ["inventory", "production"],
    }

    CASCADE_WEIGHTS: ClassVar[dict[tuple[str, str], float]] = {
        ("inventory", "production"): 0.85,
        ("inventory", "quality"): 0.55,
        ("supplier", "inventory"): 0.90,
        ("supplier", "production"): 0.75,
        ("production", "quality"): 0.80,
        ("production", "inventory"): 0.70,
        ("quality", "inventory"): 0.85,
        ("quality", "production"): 0.75,
    }

    @classmethod
    def get_affected_modules(cls, source_module: str) -> list[str]:
        """Return the list of downstream modules directly affected by source_module."""
        key = source_module.strip().lower()
        return list(cls.DEPENDENCY_MAP.get(key, []))

    @classmethod
    def get_cascade_severity(cls, source: str, target: str) -> float:
        """Return a cascade severity multiplier in [0.0, 1.0] from source to target."""
        src = source.strip().lower()
        dst = target.strip().lower()

        if src == dst and src in cls.DEPENDENCY_MAP:
            return 1.0

        direct = cls.CASCADE_WEIGHTS.get((src, dst))
        if direct is not None:
            return direct

        # Check one intermediate hop for indirect cascades (e.g., supplier -> quality via inventory)
        best_indirect = 0.0
        for mid in cls.DEPENDENCY_MAP.get(src, []):
            w1 = cls.CASCADE_WEIGHTS.get((src, mid), 0.0)
            w2 = cls.CASCADE_WEIGHTS.get((mid, dst), 0.0)
            if w1 > 0 and w2 > 0:
                best_indirect = max(best_indirect, round(w1 * w2 * 0.6, 4))
        return best_indirect

    @classmethod
    def build_dependency_graph(cls) -> dict[str, dict[str, Any]]:
        """Build a full adjacency graph describing module dependencies and weights."""
        graph: dict[str, dict[str, Any]] = {}
        for module, targets in cls.DEPENDENCY_MAP.items():
            graph[module] = {
                "targets": list(targets),
                "weights": {
                    target: cls.get_cascade_severity(module, target)
                    for target in targets
                },
            }
        return graph
