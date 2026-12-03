# StockScenario

**ERP Disruption Testing & Business Scenario Validation Toolkit**

StockScenario is a modular Python framework for stress-testing Enterprise Resource Planning (ERP) workflows using discrete-event simulation (`SimPy`), strict `Pydantic v2` domain modeling, cross-module cascade impact analysis, validation rules, and Rich reporting.

## Features

- **8 Built-in Disruption Scenarios** across Inventory, Supplier, Production, and Quality modules
- **SimPy Discrete-Event Engine** (`SimpyAdapter`) simulating multi-day shock propagation
- **Cross-Module Cascade Analysis** (`WorkflowDependencies` & `ImpactAnalyzer`) with risk scoring (0-100) and critical path detection
- **ERP Domain Validation** (`ValidationRules`) and baseline comparison (`ScenarioComparator`)
- **Multi-Format Reporting & Export** (`Reporter` via `rich`, `Exporter` for JSON, CSV, Excel, Markdown, and HTML)
- **Click CLI** (`stockscenario`) and an optional **Streamlit Dashboard** (source checkout only, see [Dashboard](#dashboard-source-checkout-only))
- **Optional Stockpyl Integration** (`StockpylAdapter`) for EOQ and reorder point optimization

## Quick Installation

```bash
pip install stockscenario
```

Requires Python 3.9 or higher. Optional extras:

```bash
pip install "stockscenario[excel]"      # Excel (.xlsx) export
pip install "stockscenario[charts]"     # matplotlib charts
pip install "stockscenario[stockpyl]"   # EOQ / reorder-point optimization adapter
pip install "stockscenario[dashboard]"  # Streamlit (needed only for the source-checkout dashboard)
pip install "stockscenario[all]"        # all of the above
```

Streamlit is **not** installed by a plain `pip install stockscenario`.

## Quick Example

```python
from stockscenario import Reporter, ScenarioEngine, Settings

engine = ScenarioEngine(Settings(simulation_days=30, random_seed=42))
results = engine.run_all()
analysis = engine.analyze_impact(results)

reporter = Reporter()
print(reporter.report_impact_analysis(analysis))
```

## CLI Usage

```bash
stockscenario list
stockscenario run stock_shortage --days 30 --seed 42
stockscenario run-all --days 30 --output-dir ./results
stockscenario analyze ./results
stockscenario validate all
stockscenario demo
stockscenario version
```

## Dashboard (source checkout only)

The Streamlit dashboard lives in the top-level `dashboard/` folder of the repository and is **not** included in the
installed wheel, so there is no dashboard command after `pip install stockscenario`. To use it, clone the repository:

```bash
git clone https://github.com/YOUR-USERNAME/stockscenario.git   # replace with the real repository URL
cd stockscenario
pip install -e ".[dashboard]"
streamlit run dashboard/app.py
```

## Documentation

- [Installation](docs/installation.md)
- [Quickstart](docs/quickstart.md)
- [Architecture](docs/architecture.md)
- [API Reference](docs/api_reference.md)
- [Scenarios Guide](docs/scenarios_guide.md)

## License

MIT License. See [LICENSE](LICENSE) for details.
