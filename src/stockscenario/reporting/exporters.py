"""Export utilities for saving ScenarioResults in JSON, CSV, Excel, Markdown, and HTML."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

import pandas as pd
from tabulate import tabulate

from stockscenario.core.results import ScenarioResult


class Exporter:
    """Exports ScenarioResult objects into multiple structured file and document formats."""

    @staticmethod
    def to_json(result: ScenarioResult, path: str) -> str:
        """Write a ScenarioResult to a JSON file and return the resolved path string."""
        out_path = Path(path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        payload = result.to_dict()
        out_path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
        return str(out_path)

    @staticmethod
    def to_csv(result: ScenarioResult, path: str) -> str:
        """Write ScenarioResult metrics and events to a CSV file via pandas."""
        out_path = Path(path)
        out_path.parent.mkdir(parents=True, exist_ok=True)

        rows: list[dict[str, Any]] = []
        for key, value in result.metrics.items():
            rows.append(
                {
                    "scenario_name": result.scenario_name,
                    "module": result.module,
                    "status": result.status,
                    "record_type": "metric",
                    "key": key,
                    "value": value,
                    "severity": "",
                    "timestamp": "",
                }
            )
        for event in result.events:
            rows.append(
                {
                    "scenario_name": result.scenario_name,
                    "module": event.module,
                    "status": result.status,
                    "record_type": "event",
                    "key": event.event_type,
                    "value": ", ".join(event.affected_items),
                    "severity": event.severity,
                    "timestamp": event.timestamp,
                }
            )
        if not rows:
            rows.append(
                {
                    "scenario_name": result.scenario_name,
                    "module": result.module,
                    "status": result.status,
                    "record_type": "summary",
                    "key": "simulation_days",
                    "value": result.simulation_days,
                    "severity": "",
                    "timestamp": "",
                }
            )

        df = pd.DataFrame(rows)
        df.to_csv(out_path, index=False, encoding="utf-8")
        return str(out_path)

    @staticmethod
    def to_excel(results: list[ScenarioResult], path: str) -> str:
        """Export one or more ScenarioResults into a multi-sheet Excel workbook."""
        try:
            import openpyxl  # noqa: F401
        except ImportError as exc:
            raise ImportError(
                "openpyxl is required for Excel export. Install with: pip install stockscenario[excel]"
            ) from exc

        out_path = Path(path)
        out_path.parent.mkdir(parents=True, exist_ok=True)

        summary_rows = [
            {
                "scenario_name": r.scenario_name,
                "module": r.module,
                "status": r.status,
                "simulation_days": r.simulation_days,
                "execution_time_ms": r.execution_time_ms,
                "event_count": len(r.events),
                "critical_events": len(r.critical_events()),
                "violation_count": len(r.violations),
            }
            for r in results
        ]

        metric_rows: list[dict[str, Any]] = []
        event_rows: list[dict[str, Any]] = []
        for r in results:
            for k, v in r.metrics.items():
                metric_rows.append(
                    {
                        "scenario_name": r.scenario_name,
                        "module": r.module,
                        "metric": k,
                        "value": str(v),
                    }
                )
            for e in r.events:
                event_rows.append(
                    {
                        "scenario_name": r.scenario_name,
                        "event_id": e.event_id,
                        "event_type": e.event_type,
                        "module": e.module,
                        "severity": e.severity,
                        "timestamp": e.timestamp,
                        "affected_items": ", ".join(e.affected_items),
                        "cascades_to": ", ".join(e.cascades_to),
                    }
                )

        with pd.ExcelWriter(out_path, engine="openpyxl") as writer:
            pd.DataFrame(summary_rows).to_excel(writer, sheet_name="Summary", index=False)
            pd.DataFrame(
                metric_rows or [{"scenario_name": "", "metric": "", "value": ""}]
            ).to_excel(writer, sheet_name="Metrics", index=False)
            pd.DataFrame(event_rows or [{"scenario_name": "", "event_type": ""}]).to_excel(
                writer, sheet_name="Events", index=False
            )

        return str(out_path)

    @staticmethod
    def to_markdown(result: ScenarioResult) -> str:
        """Render a ScenarioResult as a GitHub-flavored Markdown report."""
        lines: list[str] = [
            f"# Scenario Report: `{result.scenario_name}`",
            "",
            f"- **Module**: {result.module}",
            f"- **Status**: {result.status.upper()}",
            f"- **Simulation Days**: {result.simulation_days}",
            f"- **Execution Time**: {result.execution_time_ms:.2f} ms",
            "",
            "## Metrics",
            "",
        ]
        if result.metrics:
            metric_rows = [[k, str(v)] for k, v in result.metrics.items()]
            lines.append(tabulate(metric_rows, headers=["Metric", "Value"], tablefmt="github"))
        else:
            lines.append("_No metrics recorded._")

        lines.extend(["", "## Events", ""])
        if result.events:
            event_rows = [
                [
                    f"{e.timestamp:.1f}",
                    e.module,
                    e.event_type,
                    e.severity,
                    ", ".join(e.affected_items) or "-",
                    ", ".join(e.cascades_to) or "-",
                ]
                for e in result.events
            ]
            lines.append(
                tabulate(
                    event_rows,
                    headers=["Day", "Module", "Type", "Severity", "Affected Items", "Cascades To"],
                    tablefmt="github",
                )
            )
        else:
            lines.append("_No events generated._")

        lines.extend(["", "## Violations", ""])
        if result.violations:
            for v in result.violations:
                lines.append(f"- {v}")
        else:
            lines.append("- None")

        lines.extend(["", "## Recommendations", ""])
        if result.recommendations:
            for rec in result.recommendations:
                lines.append(f"- {rec}")
        else:
            lines.append("- None")

        return "\n".join(lines)

    @staticmethod
    def to_html(result: ScenarioResult) -> str:
        """Render a ScenarioResult as a standalone HTML report."""
        esc = html.escape
        metrics_html = "".join(
            f"<tr><td>{esc(str(k))}</td><td>{esc(str(v))}</td></tr>"
            for k, v in result.metrics.items()
        )
        events_html = "".join(
            f"<tr><td>{e.timestamp:.1f}</td><td>{esc(e.module)}</td>"
            f"<td>{esc(e.event_type)}</td><td>{esc(e.severity)}</td>"
            f"<td>{esc(', '.join(e.affected_items) or '-')}</td></tr>"
            for e in result.events
        )
        violations_html = (
            "".join(f"<li>{esc(v)}</li>" for v in result.violations)
            if result.violations
            else "<li>None</li>"
        )
        recs_html = (
            "".join(f"<li>{esc(r)}</li>" for r in result.recommendations)
            if result.recommendations
            else "<li>None</li>"
        )

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>StockScenario Report - {esc(result.scenario_name)}</title>
  <style>
    body {{ font-family: Arial, sans-serif; margin: 2rem; color: #1f2937; }}
    h1 {{ color: #111827; }}
    .meta {{ background: #f3f4f6; padding: 1rem; border-radius: 6px; margin-bottom: 1.5rem; }}
    table {{ border-collapse: collapse; width: 100%; margin-bottom: 1.5rem; }}
    th, td {{ border: 1px solid #d1d5db; padding: 0.5rem 0.75rem; text-align: left; }}
    th {{ background: #e5e7eb; }}
  </style>
</head>
<body>
  <h1>Scenario Report: {esc(result.scenario_name)}</h1>
  <div class="meta">
    <strong>Module:</strong> {esc(result.module)} |
    <strong>Status:</strong> {esc(result.status.upper())} |
    <strong>Simulation Days:</strong> {result.simulation_days} |
    <strong>Execution Time:</strong> {result.execution_time_ms:.2f} ms
  </div>
  <h2>Metrics</h2>
  <table>
    <thead><tr><th>Metric</th><th>Value</th></tr></thead>
    <tbody>{metrics_html or '<tr><td colspan="2">No metrics</td></tr>'}</tbody>
  </table>
  <h2>Events</h2>
  <table>
    <thead><tr><th>Day</th><th>Module</th><th>Type</th><th>Severity</th><th>Affected Items</th></tr></thead>
    <tbody>{events_html or '<tr><td colspan="5">No events</td></tr>'}</tbody>
  </table>
  <h2>Violations</h2>
  <ul>{violations_html}</ul>
  <h2>Recommendations</h2>
  <ul>{recs_html}</ul>
</body>
</html>
"""
