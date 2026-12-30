"""Eval runner: evaluates one or more model YAML configs against the golden set."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from evals.scoring import CaseScore, ModelScoreboardRow, aggregate_scoreboard_row, score_case
from harness.config import EvalThresholds, load_eval_thresholds, load_harness_config
from harness.invoice_agent import InvoiceExceptionAgent
from harness.models import Invoice
from harness.tools.northline import default_data_dir


@dataclass(frozen=True)
class EvalRunOutput:
    thresholds: EvalThresholds
    rows: list[ModelScoreboardRow]
    details: dict[str, list[CaseScore]]


def load_golden_set(
    golden_path: str | Path | None = None,
    *,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    path = Path(golden_path) if golden_path else default_data_dir() / "eval_golden_set.json"
    cases: list[dict[str, Any]] = json.loads(path.read_text(encoding="utf-8"))
    if limit is not None and limit > 0:
        return cases[:limit]
    return cases


def run_eval_suite(
    config_paths: list[str | Path],
    *,
    thresholds_path: str | Path = "configs/eval-thresholds.yaml",
    golden_path: str | Path | None = None,
    data_dir: str | Path | None = None,
    limit: int | None = None,
) -> EvalRunOutput:
    thresholds = load_eval_thresholds(thresholds_path)
    cases = load_golden_set(golden_path, limit=limit)

    rows: list[ModelScoreboardRow] = []
    details: dict[str, list[CaseScore]] = {}

    for cfg_path in config_paths:
        cfg = load_harness_config(cfg_path)
        agent = InvoiceExceptionAgent(cfg, data_dir=data_dir)

        case_scores: list[CaseScore] = []
        for case in cases:
            invoice = Invoice.from_dict(case["invoice"])
            result = agent.triage(invoice, emit_log=False)
            case_scores.append(score_case(case, result))

        row = aggregate_scoreboard_row(
            config_name=cfg.name,
            provider=cfg.provider,
            case_scores=case_scores,
            thresholds=thresholds,
        )
        rows.append(row)
        details[cfg.name] = case_scores

    return EvalRunOutput(thresholds=thresholds, rows=rows, details=details)
