"""Rich console reporting utilities for StockScenario results."""

from __future__ import annotations

from io import StringIO
from pathlib import Path
from typing import Any

from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from stockscenario.core.results import ScenarioResult

_STATUS_STYLES: dict[str, str] = {
    "success": "green",
    "warning": "yellow",
    "failure": "red",
}


class Reporter:
    """Formats ScenarioResults and ImpactAnalysis reports using Rich tables and panels."""

    def __init__(
        self,
        output_dir: str = "./stockscenario_output",
        format: str = "console",
    ) -> None:
        self.output_dir: Path = Path(output_dir)
        self.format: str = format.lower().strip()

    @staticmethod
    def _new_buffer_console() -> tuple[Console, StringIO]:
        buffer = StringIO()
        console = Console(
            file=buffer,
            force_terminal=False,
            no_color=True,
            width=110,
            legacy_windows=False,
        )
        return console, buffer

    def report(self, result: ScenarioResult) -> str:
        """Render a detailed Rich report for a single ScenarioResult."""
        console, buffer = self._new_buffer_console()
        status_style = _STATUS_STYLES.get(result.status, "white")

        header_text = (
            f"[bold]Scenario:[/bold] {result.scenario_name}  |  "
            f"[bold]Module:[/bold] {result.module}  |  "
            f"[bold]Status:[/bold] [{status_style}]{result.status.upper()}[/{status_style}]  |  "
            f"[bold]Days:[/bold] {result.simulation_days}  |  "
            f"[bold]Time:[/bold] {result.execution_time_ms:.2f} ms"
        )
        console.print(Panel(header_text, title="StockScenario Report", box=box.ASCII))

        # Metrics Table
        metrics_table = Table(title="Key Metrics", box=box.ASCII, show_header=True)
        metrics_table.add_column("Metric", style="bold")
        metrics_table.add_column("Value", justify="right")
        for key, value in result.metrics.items():
            metrics_table.add_row(str(key), str(value))
        if not result.metrics:
            metrics_table.add_row("(none)", "-")
        console.print(metrics_table)

        # Event Log Table
        events_table = Table(title="Event Log", box=box.ASCII, show_header=True)
        events_table.add_column("Day", justify="right")
        events_table.add_column("Module")
        events_table.add_column("Event Type")
        events_table.add_column("Severity")
        events_table.add_column("Affected Items")
        events_table.add_column("Cascades To")
        for event in result.events:
            events_table.add_row(
                f"{event.timestamp:.1f}",
                event.module,
                event.event_type,
                event.severity.upper(),
                ", ".join(event.affected_items) or "-",
                ", ".join(event.cascades_to) or "-",
            )
        if not result.events:
            events_table.add_row("-", "-", "No events", "-", "-", "-")
        console.print(events_table)

        # Violations Table
        violations_table = Table(title="Validation Violations", box=box.ASCII, show_header=True)
        violations_table.add_column("#", justify="right")
        violations_table.add_column("Violation")
        if result.violations:
            for idx, violation in enumerate(result.violations, start=1):
                violations_table.add_row(str(idx), violation)
        else:
            violations_table.add_row("0", "No validation violations detected.")
        console.print(violations_table)

        # Recommendations Table
        rec_table = Table(title="Recommendations", box=box.ASCII, show_header=True)
        rec_table.add_column("#", justify="right")
        rec_table.add_column("Action")
        if result.recommendations:
            for idx, rec in enumerate(result.recommendations, start=1):
                rec_table.add_row(str(idx), rec)
        else:
            rec_table.add_row("0", "No recommendations.")
        console.print(rec_table)

        return buffer.getvalue()

    def report_all(self, results: list[ScenarioResult]) -> str:
        """Render a consolidated summary table plus individual details for multiple scenarios."""
        console, buffer = self._new_buffer_console()

        summary_table = Table(title="Scenario Batch Summary", box=box.ASCII, show_header=True)
        summary_table.add_column("Scenario")
        summary_table.add_column("Module")
        summary_table.add_column("Status")
        summary_table.add_column("Events", justify="right")
        summary_table.add_column("Critical", justify="right")
        summary_table.add_column("Violations", justify="right")
        summary_table.add_column("Exec (ms)", justify="right")

        for res in results:
            summary_table.add_row(
                res.scenario_name,
                res.module,
                res.status.upper(),
                str(len(res.events)),
                str(len(res.critical_events())),
                str(len(res.violations)),
                f"{res.execution_time_ms:.2f}",
            )
        if not results:
            summary_table.add_row("-", "-", "-", "0", "0", "0", "0.00")

        console.print(summary_table)

        for res in results:
            console.print(self.report(res))

        return buffer.getvalue()

    def report_impact_analysis(self, analysis: dict[str, Any]) -> str:
        """Render a Rich summary for cross-module ImpactAnalyzer output."""
        console, buffer = self._new_buffer_console()

        overview = (
            f"[bold]Risk Score:[/bold] {analysis.get('risk_score', 0.0)}/100 "
            f"({str(analysis.get('risk_level', 'low')).upper()})  |  "
            f"[bold]Financial Impact:[/bold] {analysis.get('total_financial_impact', 0.0):,.2f}  |  "
            f"[bold]Recovery Est.:[/bold] {analysis.get('recovery_time_estimate_days', 0.0)} days\n"
            f"[bold]Critical Path:[/bold] {' -> '.join(analysis.get('critical_path', [])) or 'N/A'}"
        )
        console.print(Panel(overview, title="Cross-Module Impact Analysis", box=box.ASCII))

        mod_table = Table(title="Module Exposure Breakdown", box=box.ASCII, show_header=True)
        mod_table.add_column("Module")
        mod_table.add_column("Direct Events", justify="right")
        mod_table.add_column("Cascaded Events", justify="right")
        mod_table.add_column("Severity Score", justify="right")
        mod_table.add_column("Cascaded From")

        cross_impact = analysis.get("cross_module_impact", {})
        for mod_name, info in cross_impact.items():
            mod_table.add_row(
                mod_name,
                str(info.get("direct_events", 0)),
                str(info.get("cascaded_events", 0)),
                f"{info.get('severity_score', 0.0):.2f}",
                ", ".join(info.get("cascaded_from", [])) or "-",
            )
        if not cross_impact:
            mod_table.add_row("-", "0", "0", "0.00", "-")
        console.print(mod_table)

        recs = analysis.get("recommendations", [])
        if recs:
            rec_table = Table(title="Strategic Recommendations", box=box.ASCII, show_header=True)
            rec_table.add_column("#", justify="right")
            rec_table.add_column("Recommendation")
            for idx, rec in enumerate(recs, start=1):
                rec_table.add_row(str(idx), str(rec))
            console.print(rec_table)

        return buffer.getvalue()
