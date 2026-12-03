# Installation

## Requirements

- Python 3.9 or higher
- `pip` >= 22.0

## Standard Installation

Install the core `stockscenario` package:

```bash
pip install stockscenario
```

## Optional Feature Extras

StockScenario supports optional extras for dashboards, Excel export, charts, and `stockpyl` inventory optimization:

```bash
# Streamlit (only needed to run the dashboard from a source checkout, see below)
pip install "stockscenario[dashboard]"

# Excel (.xlsx) export via openpyxl
pip install "stockscenario[excel]"

# Stockpyl optimization adapter
pip install "stockscenario[stockpyl]"

# Charts support via matplotlib
pip install "stockscenario[charts]"

# Everything included
pip install "stockscenario[all]"
```

## Development Setup

Clone the repository and install in editable mode with development dependencies (`pytest`, `pytest-cov`, `black`, `ruff`, `mypy`):

```bash
git clone https://github.com/YOUR-USERNAME/stockscenario.git  # replace with the real repository URL
cd stockscenario
pip install -e ".[dev]"
```

Verify the installation:

```bash
stockscenario version
pytest tests/ -v
```

## Dashboard (source checkout only)

The Streamlit dashboard (`dashboard/app.py`) is part of the repository and the source distribution, but it is not
installed into `site-packages` by the wheel. Run it from a cloned repository:

```bash
pip install -e ".[dashboard]"
streamlit run dashboard/app.py
```
