"""Tests for StockScenario Click CLI commands."""

from __future__ import annotations

from pathlib import Path

import pytest
from click.testing import CliRunner

from stockscenario.cli.main import app


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


def test_cli_version_and_list(runner: CliRunner) -> None:
    ver_res = runner.invoke(app, ["version"])
    assert ver_res.exit_code == 0
    assert "0.1.0" in ver_res.output

    list_res = runner.invoke(app, ["list"])
    assert list_res.exit_code == 0
    assert "stock_shortage" in list_res.output
    assert "batch_rejection" in list_res.output


@pytest.mark.parametrize("fmt", ["console", "json", "csv"])
def test_cli_run_formats(runner: CliRunner, tmp_path: Path, fmt: str) -> None:
    res = runner.invoke(
        app,
        [
            "run",
            "demand_spike",
            "--days",
            "10",
            "--seed",
            "7",
            "--output-format",
            fmt,
            "--output-dir",
            str(tmp_path),
        ],
    )
    assert res.exit_code == 0
    if fmt == "json":
        assert (tmp_path / "demand_spike_result.json").exists()
    elif fmt == "csv":
        assert (tmp_path / "demand_spike_result.csv").exists()
    else:
        assert "demand_spike" in res.output


def test_cli_run_unknown_scenario_fails(runner: CliRunner) -> None:
    res = runner.invoke(app, ["run", "does_not_exist"])
    assert res.exit_code != 0
    assert "not registered" in res.output


def test_cli_run_all_and_analyze_roundtrip(runner: CliRunner, tmp_path: Path) -> None:
    run_all_res = runner.invoke(
        app,
        ["run-all", "--days", "10", "--output-dir", str(tmp_path)],
    )
    assert run_all_res.exit_code == 0
    json_files = list(tmp_path.glob("*.json"))
    assert len(json_files) == 8

    analyze_res = runner.invoke(app, ["analyze", str(tmp_path)])
    assert analyze_res.exit_code == 0
    assert "Cross-Module Impact Analysis" in analyze_res.output


def test_cli_demo_and_validate(runner: CliRunner) -> None:
    demo_res = runner.invoke(app, ["demo"])
    assert demo_res.exit_code == 0
    assert "Scenario Batch Summary" in demo_res.output

    val_ok = runner.invoke(app, ["validate", "all"])
    assert val_ok.exit_code == 0
    assert "0 violations" in val_ok.output

    val_strict = runner.invoke(app, ["validate", "supplier", "--strict"])
    assert val_strict.exit_code != 0
    assert "VIOLATION" in val_strict.output
