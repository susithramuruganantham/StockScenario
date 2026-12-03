"""Production failure and schedule delay cascade example."""

from stockscenario import Reporter, ScenarioEngine, Settings


def main() -> None:
    engine = ScenarioEngine(config=Settings(simulation_days=30, random_seed=99))
    machine_res = engine.run("machine_failure", down_days=6, machine_count=1)
    delay_res = engine.run("production_delay", delay_days=5, sla_buffer_days=2.0)

    analysis = engine.analyze_impact([machine_res, delay_res])
    reporter = Reporter()
    print(reporter.report_all([machine_res, delay_res]))
    print(reporter.report_impact_analysis(analysis))


if __name__ == "__main__":
    main()
