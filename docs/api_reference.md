# API Reference

## Configuration

### `Settings` (`stockscenario.config.Settings`)
Pydantic configuration model:
- `simulation_days: int = 30`
- `random_seed: int = 42`
- `currency: str = "USD"`
- `time_unit: str = "days"`
- `log_level: str = "INFO"`
- `output_dir: str = "./stockscenario_output"`
- `enable_cross_module_impact: bool = True`
- `max_scenarios_per_run: int = 100`

## Core Engine & Results

### `ScenarioEngine` (`stockscenario.core.engine.ScenarioEngine`)
- `__init__(config: Optional[Settings] = None)`
- `register_scenario(scenario, name=None, metadata=None)`
- `run(scenario_name: str, **kwargs) -> ScenarioResult`
- `run_all(**kwargs) -> list[ScenarioResult]`
- `run_batch(scenario_names: list[str], **kwargs) -> list[ScenarioResult]`
- `get_registry() -> ScenarioRegistry`
- `analyze_impact(results: list[ScenarioResult]) -> dict`

### `ScenarioEvent` (`stockscenario.core.events.ScenarioEvent`)
Fields: `event_id`, `event_type`, `module`, `severity`, `timestamp`, `affected_items`, `impact_data`, `cascades_to`, `description`.

### `ScenarioResult` (`stockscenario.core.results.ScenarioResult`)
Fields: `scenario_name`, `module`, `status`, `events`, `metrics`, `violations`, `recommendations`, `execution_time_ms`, `simulation_days`.
Methods: `summary()`, `to_dict()`, `critical_events()`.

## Domain Models

- `InventoryItem`: `is_below_reorder_point`, `days_of_supply`, `stockout_risk_score`
- `InventoryState`: `total_value`, `stockout_items`
- `Supplier`: `risk_level`
- `ProductionOrder`, `Machine`
- `QualityBatch`: `defect_rate`

## Workflows & Validation

- `WorkflowDependencies`: `get_affected_modules()`, `get_cascade_severity()`, `build_dependency_graph()`
- `ImpactAnalyzer`: `analyze()`, `compute_risk_score()`, `identify_critical_path()`, `generate_recommendations()`
- `ValidationRules`: `validate_inventory()`, `validate_supplier()`, `validate_production()`, `validate_quality()`, `validate_scenario_result()`
- `ScenarioComparator`: `compare()`, `diff_metrics()`, `rank_scenarios()`, `find_worst_case()`

## Adapters & Reporting

- `SimpyAdapter`: Discrete-event simulation using `simpy.Environment`
- `StockpylAdapter`: Optional `stockpyl` integration (`compute_eoq()`, `optimize_reorder_points()`)
- `Reporter`: `report()`, `report_all()`, `report_impact_analysis()`
- `Exporter`: `to_json()`, `to_csv()`, `to_excel()`, `to_markdown()`, `to_html()`
