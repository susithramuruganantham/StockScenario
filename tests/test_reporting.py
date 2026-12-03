"""Tests for Reporter and Exporter output generation."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from stockscenario.core.engine import ScenarioEngine
from stockscenario.core.results import ScenarioResult
from stockscenario.reporting import Exporter, Reporter


@pytest.fixture
def sample_result() -> ScenarioResult:
    engine = ScenarioEngine()
    return engine.run("stock_shortage", shortage_count=2)


def test_reporter_single_and_all(sample_result: ScenarioResult) -> None:
    reporter = Reporter(output_dir="./tmp_out")
    single_text = reporter.report(sample_result)
    assert "stock_shortage" in single_text
    assert "Key Metrics" in single_text
    assert "Event Log" in single_text
    assert "Recommendations" in single_text

    engine = ScenarioEngine()
    results = engine.run_batch(["stock_shortage", "delivery_delay"])
    batch_text = reporter.report_all(results)
    assert "Scenario Batch Summary" in batch_text
    assert "delivery_delay" in batch_text

    analysis = engine.analyze_impact(results)
    impact_text = reporter.report_impact_analysis(analysis)
    assert "Cross-Module Impact Analysis" in impact_text
    assert "Module Exposure Breakdown" in impact_text


def test_reporter_empty_inputs() -> None:
    reporter = Reporter()
    empty_batch = reporter.report_all([])
    assert "Scenario Batch Summary" in empty_batch

    empty_impact = reporter.report_impact_analysis({})
    assert "Cross-Module Impact Analysis" in empty_impact


def test_exporter_json_and_csv(sample_result: ScenarioResult, tmp_path: Path) -> None:
    json_path = tmp_path / "nested" / "result.json"
    saved_json = Exporter.to_json(sample_result, str(json_path))
    assert Path(saved_json).exists()
    loaded = json.loads(Path(saved_json).read_text(encoding="utf-8"))
    reconstructed = ScenarioResult(**loaded)
    assert reconstructed.scenario_name == sample_result.scenario_name

    csv_path = tmp_path / "nested" / "result.csv"
    saved_csv = Exporter.to_csv(sample_result, str(csv_path))
    assert Path(saved_csv).exists()
    df = pd.read_csv(saved_csv)
    assert not df.empty
    assert "record_type" in df.columns


def test_exporter_markdown_and_html(sample_result: ScenarioResult) -> None:
    md = Exporter.to_markdown(sample_result)
    assert "# Scenario Report: `stock_shortage`" in md
    assert "## Metrics" in md
    assert "## Events" in md

    html_doc = Exporter.to_html(sample_result)
    assert "<!DOCTYPE html>" in html_doc
    assert "stock_shortage" in html_doc
    assert "<table>" in html_doc


def test_exporter_excel(sample_result: ScenarioResult, tmp_path: Path) -> None:
    pytest.importorskip("openpyxl")
    xlsx_path = tmp_path / "report.xlsx"
    saved = Exporter.to_excel([sample_result], str(xlsx_path))
    assert Path(saved).exists()
    sheets = pd.ExcelFile(saved).sheet_names
    assert set(sheets) == {"Summary", "Metrics", "Events"}
