# Contributing to StockScenario

Contributions, bug reports, and new ERP disruption scenarios are welcome!

## Development Workflow

1. Fork and clone the repository.
2. Install editable package with dev tools:
   ```bash
   pip install -e ".[dev]"
   ```
3. Run the test suite:
   ```bash
   pytest tests/ -v
   ```
4. Check formatting, linting, and static types:
   ```bash
   black --check src tests
   ruff check src tests
   mypy src
   ```

## Adding a New Scenario

1. Implement a class with `name`, `description`, `module`, `tags`, and `run(state, config, **kwargs) -> ScenarioResult`.
2. Export it in `src/stockscenario/scenarios/__init__.py` or register it dynamically via `engine.register_scenario(...)`.
3. Add unit and integration tests under `tests/`.
