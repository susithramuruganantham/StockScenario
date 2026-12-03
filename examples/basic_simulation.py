"""Basic StockScenario simulation example."""

from stockscenario import Reporter, ScenarioEngine, Settings


def main() -> None:
    config = Settings(simulation_days=30, random_seed=42)
    engine = ScenarioEngine(config=config)

    print("Registered scenarios:", [s["name"] for s in engine.get_registry().list_all()])

    result = engine.run("stock_shortage", shortage_count=2)
    reporter = Reporter()
    print(reporter.report(result))


if __name__ == "__main__":
    main()
