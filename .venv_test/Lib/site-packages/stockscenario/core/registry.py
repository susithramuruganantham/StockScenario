"""Scenario registry for discovering and organizing ERP disruption scenarios."""

from __future__ import annotations

from typing import Any


class ScenarioRegistry:
    """Registry managing available scenario classes and their metadata."""

    def __init__(self) -> None:
        self._scenarios: dict[str, dict[str, Any]] = {}

    def register(
        self,
        name: str,
        scenario_cls: Any,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Register a scenario class under a unique name."""
        if not name or not name.strip():
            raise ValueError("Scenario name must be a non-empty string.")

        key = name.strip()
        meta: dict[str, Any] = {
            "name": key,
            "description": getattr(scenario_cls, "description", ""),
            "module": getattr(scenario_cls, "module", "general"),
            "tags": list(getattr(scenario_cls, "tags", [])),
        }
        if metadata:
            meta.update(metadata)
            meta["name"] = key

        self._scenarios[key] = {
            "cls": scenario_cls,
            "metadata": meta,
        }

    def get(self, name: str) -> Any:
        """Retrieve a registered scenario class by name."""
        if name not in self._scenarios:
            available = ", ".join(sorted(self._scenarios.keys())) or "none"
            raise KeyError(f"Scenario '{name}' is not registered. Available: {available}")
        return self._scenarios[name]["cls"]

    def list_all(self) -> list[dict[str, Any]]:
        """List metadata dictionaries for all registered scenarios."""
        return [dict(entry["metadata"]) for entry in self._scenarios.values()]

    def filter_by_module(self, module: str) -> list[dict[str, Any]]:
        """Return metadata for scenarios belonging to a given ERP module."""
        target = module.strip().lower()
        return [
            dict(entry["metadata"])
            for entry in self._scenarios.values()
            if str(entry["metadata"].get("module", "")).lower() == target
        ]

    def filter_by_tag(self, tag: str) -> list[dict[str, Any]]:
        """Return metadata for scenarios containing the specified tag."""
        target = tag.strip().lower()
        return [
            dict(entry["metadata"])
            for entry in self._scenarios.values()
            if any(str(t).lower() == target for t in entry["metadata"].get("tags", []))
        ]

    def __contains__(self, name: str) -> bool:
        return name in self._scenarios

    def __len__(self) -> int:
        return len(self._scenarios)
