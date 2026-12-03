# Quickstart Guide

Run your first ERP disruption simulation in under 5 minutes.

## 1. Python API

```python
from stockscenario import Reporter, ScenarioEngine, Settings

# Configure a 30-day deterministic simulation
config = Settings(simulation_days=30, random_seed=42)
engine = ScenarioEngine(config=config)

# Run an inventory stock shortage scenario
result = engine.run("stock_shortage", shortage_count=2)

# Print Rich-formatted report
reporter = Reporter()
print(reporter.report(result))
```

## 2. Run All 8 Scenarios & Cross-Module Impact Analysis

```python
from stockscenario import Exporter, Reporter, ScenarioEngine

engine = ScenarioEngine()
results = engine.run_all()
analysis = engine.analyze_impact(results)

reporter = Reporter()
print(reporter.report_impact_analysis(analysis))

# Export any result to JSON, CSV, Markdown, or HTML
Exporter.to_json(results[0], "./output/result.json")
```

## 3. Command-Line Interface

```bash
# List all available scenarios
stockscenario list

# Run a single scenario
stockscenario run delivery_delay --days 30 --seed 42 --output-format console

# Run all 8 scenarios and save JSON results
stockscenario run-all --days 30 --output-dir ./results

# Analyze saved JSON results
stockscenario analyze ./results

# Launch full interactive demo
stockscenario demo
```
