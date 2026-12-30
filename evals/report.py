"""Format eval results as a Markdown scoreboard table and structured JSON."""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any

from evals.runner import EvalRunOutput


def format_scoreboard_markdown(output: EvalRunOutput, *, title: str | None = None) -> str:
    t = output.thresholds
    lines: list[str] = []
    if title:
        lines.append(f"## {title}")
        lines.append("")

    lines.append(
        f"Gate thresholds: accuracy >= **{t.min_decision_accuracy:.0%}**, "
        f"rubric >= **{t.min_rubric_score:.0%}**, "
        f"p95 latency <= **{t.max_p95_latency_ms:.0f} ms**, "
        f"cost/1k <= **${t.max_cost_per_1k_usd:.2f}**."
    )
    lines.append("")
    lines.append(
        "| Config | Provider | Cases | Accuracy | Rubric | Avg Latency | P95 Latency | "
        "Est. Cost / 1k | API Calls | Verdict | Notes |"
    )
    lines.append(
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |"
    )

    for row in output.rows:
        notes = "All gates passed" if not row.failed_checks else "; ".join(row.failed_checks)
        verdict_badge = "**SHIP**" if row.verdict == "SHIP" else "**DON'T SHIP**"
        lines.append(
            f"| `{row.config_name}` | {row.provider} | {row.cases_evaluated} | "
            f"{row.decision_accuracy:.1%} | {row.rubric_score:.1%} | "
            f"{row.avg_latency_ms:.0f} ms | {row.p95_latency_ms:.0f} ms | "
            f"${row.cost_per_1k_usd:.3f} | {row.total_api_calls} | "
            f"{verdict_badge} | {notes} |"
        )

    return "\n".join(lines) + "\n"


def format_scoreboard_json(output: EvalRunOutput) -> str:
    payload: dict[str, Any] = {
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "thresholds": asdict(output.thresholds),
        "scoreboard": [r.to_dict() for r in output.rows],
        "cases": {
            cfg: [c.to_dict() for c in scores]
            for cfg, scores in output.details.items()
        },
    }
    return json.dumps(payload, indent=2) + "\n"
