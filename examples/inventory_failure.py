"""Inventory failure & demand spike stress test example."""

from stockscenario import Exporter, Reporter, ScenarioEngine, Settings


def main() -> None:
    engine = ScenarioEngine(config=Settings(simulation_days=21, random_seed=101))
    shortage_result = engine.run("stock_shortage", shortage_count=3)
    spike_result = engine.run("demand_spike", spike_multiplier=3.5)

    reporter = Reporter()
    print(reporter.report_all([shortage_result, spike_result]))
    print("\nMarkdown Preview:\n")
    print(Exporter.to_markdown(spike_result))


if __name__ == "__main__":
    main()
