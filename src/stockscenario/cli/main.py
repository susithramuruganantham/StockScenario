"""Click-based CLI entry point for StockScenario."""

from __future__ import annotations

import json
from io import StringIO
from pathlib import Path

import click
from rich import box
from rich.console import Console
from rich.table import Table

from stockscenario import __version__
from stockscenario.config import Settings
from stockscenario.core.engine import ScenarioEngine
from stockscenario.core.results import ScenarioResult
from stockscenario.models import create_default_state
from stockscenario.reporting.exporters import Exporter
from stockscenario.reporting.reporter import Reporter
from stockscenario.validation.rules import ValidationRules


def _get_version() -> str:
    return __version__


@click.group()
def app() -> None:
    """StockScenario: ERP Disruption Testing & Business Scenario Validation CLI."""


@app.command("version")
def version_cmd() -> None:
    """Print the installed StockScenario version."""
    click.echo(f"stockscenario {_get_version()}")


@app.command("list")
def list_cmd() -> None:
    """List all available ERP disruption scenarios."""
    engine = ScenarioEngine()
    scenarios = engine.get_registry().list_all()

    buf = StringIO()
    console = Console(file=buf, force_terminal=False, no_color=True, width=110)
    table = Table(title="Available StockScenario Scenarios", box=box.ASCII, show_header=True)
    table.add_column("Name", style="bold")
    table.add_column("Module")
    table.add_column("Tags")
    table.add_column("Description")

    for entry in scenarios:
        table.add_row(
            str(entry["name"]),
            str(entry["module"]),
            ", ".join(entry.get("tags", [])),
            str(entry.get("description", "")),
        )
    console.print(table)
    click.echo(buf.getvalue())


@app.command("run")
@click.argument("scenario_name")
@click.option("--days", default=30, show_default=True, type=int, help="Simulation horizon in days.")
@click.option("--seed", default=42, show_default=True, type=int, help="Random seed.")
@click.option(
    "--output-format",
    default="console",
    show_default=True,
    type=click.Choice(["console", "json", "csv"], case_sensitive=False),
    help="Output format.",
)
@click.option(
    "--output-dir",
    default="./stockscenario_output",
    show_default=True,
    type=click.Path(file_okay=False, path_type=Path),
    help="Output directory for saved reports.",
)
def run_cmd(
    scenario_name: str,
    days: int,
    seed: int,
    output_format: str,
    output_dir: Path,
) -> None:
    """Run a single named ERP disruption scenario."""
    cfg = Settings(simulation_days=days, random_seed=seed, output_dir=str(output_dir))
    engine = ScenarioEngine(config=cfg)

    try:
        result = engine.run(scenario_name)
    except KeyError as exc:
        raise click.ClickException(str(exc)) from exc

    fmt = output_format.lower()
    if fmt == "json":
        out_file = output_dir / f"{scenario_name}_result.json"
        saved = Exporter.to_json(result, str(out_file))
        click.echo(f"Saved JSON result to {saved}")
    elif fmt == "csv":
        out_file = output_dir / f"{scenario_name}_result.csv"
        saved = Exporter.to_csv(result, str(out_file))
        click.echo(f"Saved CSV result to {saved}")
    else:
        reporter = Reporter(output_dir=str(output_dir), format="console")
        click.echo(reporter.report(result))


@app.command("run-all")
@click.option("--days", default=30, show_default=True, type=int, help="Simulation horizon in days.")
@click.option(
    "--output-dir",
    default="./stockscenario_output",
    show_default=True,
    type=click.Path(file_okay=False, path_type=Path),
    help="Directory to export JSON scenario results.",
)
def run_all_cmd(days: int, output_dir: Path) -> None:
    """Run all registered scenarios and save results to output-dir."""
    cfg = Settings(simulation_days=days, output_dir=str(output_dir))
    engine = ScenarioEngine(config=cfg)
    results = engine.run_all()
    analysis = engine.analyze_impact(results)

    output_dir.mkdir(parents=True, exist_ok=True)
    for res in results:
        Exporter.to_json(res, str(output_dir / f"{res.scenario_name}.json"))

    reporter = Reporter(output_dir=str(output_dir))
    click.echo(reporter.report_all(results))
    click.echo(reporter.report_impact_analysis(analysis))
    click.echo(f"Exported {len(results)} JSON results to {output_dir}")


@app.command("analyze")
@click.argument(
    "results_dir",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
)
def analyze_cmd(results_dir: Path) -> None:
    """Analyze saved JSON scenario results inside RESULTS_DIR."""
    json_files = sorted(results_dir.glob("*.json"))
    if not json_files:
        raise click.ClickException(f"No JSON result files found in {results_dir}")

    results: list[ScenarioResult] = []
    for jf in json_files:
        try:
            payload = json.loads(jf.read_text(encoding="utf-8"))
            results.append(ScenarioResult(**payload))
        except Exception as exc:
            raise click.ClickException(f"Failed to parse {jf.name}: {exc}") from exc

    engine = ScenarioEngine()
    analysis = engine.analyze_impact(results)
    reporter = Reporter(output_dir=str(results_dir))
    click.echo(reporter.report_impact_analysis(analysis))


@app.command("demo")
def demo_cmd() -> None:
    """Run a full end-to-end demonstration across all 8 built-in scenarios."""
    engine = ScenarioEngine(config=Settings(simulation_days=30, random_seed=42))
    results = engine.run_all()
    analysis = engine.analyze_impact(results)

    reporter = Reporter()
    click.echo(reporter.report_all(results))
    click.echo(reporter.report_impact_analysis(analysis))


@app.command("validate")
@click.argument(
    "module",
    type=click.Choice(
        ["inventory", "supplier", "production", "quality", "all"], case_sensitive=False
    ),
)
@click.option("--strict", is_flag=True, help="Treat warnings or non-empty violations as failure.")
def validate_cmd(module: str, strict: bool) -> None:
    """Run domain validation rules on sample ERP data for MODULE."""
    state = create_default_state()
    target = module.lower()
    violations: list[str] = []

    if target in ("inventory", "all"):
        violations.extend(ValidationRules.validate_inventory(state["inventory"]))
        if strict:
            for iid, item in state["inventory"].items.items():
                if item.is_below_reorder_point:
                    violations.append(f"Strict[{iid}]: quantity below reorder point.")

    if target in ("supplier", "all"):
        for sup in state["suppliers"]:
            violations.extend(ValidationRules.validate_supplier(sup))
            if strict and sup.risk_level in ("high", "critical"):
                violations.append(
                    f"Strict[{sup.supplier_id}]: supplier risk_level is '{sup.risk_level}'."
                )

    if target in ("production", "all"):
        for order in state["production_orders"]:
            violations.extend(ValidationRules.validate_production(order))

    if target in ("quality", "all"):
        for batch in state["quality_batches"]:
            violations.extend(ValidationRules.validate_quality(batch))

    if violations:
        for msg in violations:
            click.echo(f"VIOLATION: {msg}")
        if strict:
            raise click.ClickException(f"Validation failed with {len(violations)} violation(s).")
    else:
        click.echo(f"Validation passed for module '{target}' with 0 violations.")
