"""Supplier delivery delay & order cancellation example."""

from stockscenario import Reporter, ScenarioComparator, ScenarioEngine, Settings


def main() -> None:
    engine = ScenarioEngine(config=Settings(simulation_days=30, random_seed=7))
    mild_delay = engine.run("delivery_delay", delay_days=3, supplier_id="SUP-001")
    severe_delay = engine.run("delivery_delay", delay_days=10, supplier_id="SUP-001")
    cancellation = engine.run("order_cancellation", supplier_id="SUP-002")

    comparator = ScenarioComparator()
    diff = comparator.compare(mild_delay, severe_delay)
    print("Comparison Mild vs Severe Delay:", diff)

    reporter = Reporter()
    print(reporter.report_all([mild_delay, severe_delay, cancellation]))


if __name__ == "__main__":
    main()
