"""Complete end-to-end ERP disruption simulation across all 8 scenarios."""

from pathlib import Path

from stockscenario import Exporter, Reporter, ScenarioComparator, ScenarioEngine, Settings


def main() -> None:
    output_dir = Path("./stockscenario_output/complete_example")
    config = Settings(simulation_days=30, random_seed=42, output_dir=str(output_dir))
    engine = ScenarioEngine(config=config)

    results = engine.run_all()
    analysis = engine.analyze_impact(results)

    comparator = ScenarioComparator()
    worst = comparator.find_worst_case(results)
    ranked = comparator.rank_scenarios(results, by="risk_score")

    reporter = Reporter(output_dir=str(output_dir))
    print(reporter.report_impact_analysis(analysis))
    print(f"Worst-case scenario: {worst.scenario_name} (status={worst.status})")
    print("Scenario ranking:", [r.scenario_name for r in ranked])

    for res in results:
        Exporter.to_json(res, str(output_dir / f"{res.scenario_name}.json"))


if __name__ == "__main__":
    main()
