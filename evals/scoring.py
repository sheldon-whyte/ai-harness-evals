"""Scoring logic for decision accuracy, explanation rubric checks, and SHIP gate."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from harness.config import EvalThresholds
from harness.models import TriageResult


@dataclass(frozen=True)
class CaseScore:
    case_id: str
    category: str
    expected_decision: str
    actual_decision: str
    decision_correct: bool
    rubric_score: float
    latency_ms: float
    estimated_cost_usd: float
    model_id: str
    tier: str
    api_calls: int
    explanation: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ModelScoreboardRow:
    config_name: str
    provider: str
    models_used: list[str]
    cases_evaluated: int
    decision_accuracy: float
    rubric_score: float
    avg_latency_ms: float
    p95_latency_ms: float
    total_cost_usd: float
    cost_per_1k_usd: float
    total_api_calls: int
    verdict: str  # "SHIP" or "DON'T SHIP"
    failed_checks: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def score_explanation_rubric(
    explanation: str,
    rubric_keywords: list[str],
    rubric_required_facts: list[str],
) -> float:
    """Score an explanation from 0.0 to 1.0 on conciseness, keywords, and cited facts."""
    text = explanation.strip()
    if len(text) < 20:
        return 0.0

    lower = text.lower()
    # 1. At least one domain keyword present (0.5 weight)
    kw_hit = any(kw.lower() in lower for kw in rubric_keywords) if rubric_keywords else True
    kw_score = 0.5 if kw_hit else 0.0

    # 2. Required factual citations (PO number, key quantity, prior invoice ID) (0.35 weight)
    if rubric_required_facts:
        facts_hit = sum(1 for fact in rubric_required_facts if fact.lower() in lower)
        fact_score = 0.35 * (facts_hit / len(rubric_required_facts))
    else:
        fact_score = 0.35

    # 3. Substantive explanation length (0.15 weight)
    length_score = 0.15 if len(text) >= 45 else 0.07

    return round(min(1.0, kw_score + fact_score + length_score), 4)


def score_case(case: dict[str, Any], result: TriageResult) -> CaseScore:
    expected = str(case["expected_decision"])
    actual = result.decision.decision
    decision_correct = actual == expected
    rubric = score_explanation_rubric(
        result.decision.explanation,
        list(case.get("rubric_keywords", [])),
        list(case.get("rubric_required_facts", [])),
    )
    return CaseScore(
        case_id=str(case["case_id"]),
        category=str(case["category"]),
        expected_decision=expected,
        actual_decision=actual,
        decision_correct=decision_correct,
        rubric_score=rubric,
        latency_ms=result.trace.latency_ms,
        estimated_cost_usd=result.trace.estimated_cost_usd,
        model_id=result.trace.model_id,
        tier=result.trace.tier,
        api_calls=result.trace.api_calls,
        explanation=result.decision.explanation,
    )


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((pct / 100.0) * (len(ordered) - 1)))))
    return round(ordered[idx], 1)


def aggregate_scoreboard_row(
    *,
    config_name: str,
    provider: str,
    case_scores: list[CaseScore],
    thresholds: EvalThresholds,
) -> ModelScoreboardRow:
    n = len(case_scores)
    if n == 0:
        raise ValueError("Cannot aggregate an empty list of case scores.")

    accuracy = sum(1 for c in case_scores if c.decision_correct) / n
    rubric_avg = sum(c.rubric_score for c in case_scores) / n
    latencies = [c.latency_ms for c in case_scores]
    avg_latency = round(sum(latencies) / n, 1)
    p95_latency = _percentile(latencies, 95.0)
    total_cost = round(sum(c.estimated_cost_usd for c in case_scores), 6)
    cost_per_1k = round((total_cost / n) * 1000.0, 4)
    total_api_calls = sum(c.api_calls for c in case_scores)
    models_used = sorted({c.model_id for c in case_scores})

    failed: list[str] = []
    if accuracy < thresholds.min_decision_accuracy:
        failed.append(
            f"accuracy {accuracy:.1%} < {thresholds.min_decision_accuracy:.0%}"
        )
    if rubric_avg < thresholds.min_rubric_score:
        failed.append(
            f"rubric {rubric_avg:.1%} < {thresholds.min_rubric_score:.0%}"
        )
    if p95_latency > thresholds.max_p95_latency_ms:
        failed.append(
            f"p95 {p95_latency:.0f}ms > {thresholds.max_p95_latency_ms:.0f}ms"
        )
    if cost_per_1k > thresholds.max_cost_per_1k_usd:
        failed.append(
            f"cost/1k ${cost_per_1k:.2f} > ${thresholds.max_cost_per_1k_usd:.2f}"
        )

    verdict = "SHIP" if not failed else "DON'T SHIP"

    return ModelScoreboardRow(
        config_name=config_name,
        provider=provider,
        models_used=models_used,
        cases_evaluated=n,
        decision_accuracy=round(accuracy, 4),
        rubric_score=round(rubric_avg, 4),
        avg_latency_ms=avg_latency,
        p95_latency_ms=p95_latency,
        total_cost_usd=total_cost,
        cost_per_1k_usd=cost_per_1k,
        total_api_calls=total_api_calls,
        verdict=verdict,
        failed_checks=failed,
    )
