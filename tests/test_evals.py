"""Tests for the eval suite, rubric scoring, and SHIP / DON'T SHIP gate."""

from __future__ import annotations

from pathlib import Path

from evals.report import format_scoreboard_json, format_scoreboard_markdown
from evals.runner import load_golden_set, run_eval_suite

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_golden_set_has_at_least_30_cases() -> None:
    cases = load_golden_set(REPO_ROOT / "data" / "eval_golden_set.json")
    assert 30 <= len(cases) <= 40


def test_offline_eval_gate_ship_and_dont_ship() -> None:
    output = run_eval_suite(
        [
            REPO_ROOT / "configs" / "offline-routed.yaml",
            REPO_ROOT / "configs" / "offline-fast.yaml",
            REPO_ROOT / "configs" / "offline-weak.yaml",
        ],
        thresholds_path=REPO_ROOT / "configs" / "eval-thresholds.yaml",
    )
    by_name = {r.config_name: r for r in output.rows}

    assert by_name["offline-routed"].verdict == "SHIP"
    assert by_name["offline-routed"].decision_accuracy >= 0.95

    assert by_name["offline-fast-only"].verdict == "DON'T SHIP"
    assert by_name["offline-weak-candidate"].verdict == "DON'T SHIP"

    md = format_scoreboard_markdown(output)
    assert "| Config |" in md
    assert "**SHIP**" in md
    assert "**DON'T SHIP**" in md

    raw_json = format_scoreboard_json(output)
    assert '"scoreboard"' in raw_json
