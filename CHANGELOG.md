# Changelog

All notable changes to StockScenario are documented in this file.

## [Unreleased]

### Changed
- `stockscenario.__version__` and `stockscenario version` now read the installed distribution metadata (fallback `0.1.0` in an uninstalled source tree).
- Added `[project.urls]` placeholders (to be replaced before publishing) and aligned mypy's `python_version` with `requires-python`.
- Documented the Streamlit dashboard as a source-checkout feature; it is not packaged in the wheel.

## [0.1.0] - 2026-11-30

### Added
- Initial release of `stockscenario` package using `src/` layout and `hatchling` build system.
- Pydantic v2 `Settings` configuration and `InventoryItem`, `InventoryState`, `Supplier`, `ProductionOrder`, `Machine`, `QualityBatch` domain models.
- Core `ScenarioEngine`, `ScenarioRegistry`, `ScenarioEvent`, and `ScenarioResult` classes.
- 8 built-in ERP disruption scenarios: `stock_shortage`, `demand_spike`, `delivery_delay`, `order_cancellation`, `machine_failure`, `production_delay`, `damaged_goods`, and `batch_rejection`.
- `SimpyAdapter` discrete-event simulator and optional `StockpylAdapter` optimization wrapper.
- `WorkflowDependencies` and `ImpactAnalyzer` for cross-module cascade scoring and critical path analysis.
- `ValidationRules` and `ScenarioComparator` for business rule validation and scenario diffing.
- `Reporter` (Rich console tables/panels) and `Exporter` (JSON, CSV, Excel, Markdown, HTML).
- Click CLI (`stockscenario`) and Streamlit dashboard (`dashboard/app.py`).
- Comprehensive pytest suite, documentation, and runnable example scripts.
