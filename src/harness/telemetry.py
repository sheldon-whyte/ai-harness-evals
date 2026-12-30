"""Structured JSON logging and token/cost accounting for the harness."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Any

from harness.config import ModelSpec
from harness.models import HarnessTrace

logger = logging.getLogger("ai_harness")


def estimate_cost_usd(input_tokens: int, output_tokens: int, model: ModelSpec) -> float:
    """Estimate USD cost for a model call from configured per-1M token pricing."""
    in_cost = (input_tokens / 1_000_000.0) * model.input_cost_per_1m_usd
    out_cost = (output_tokens / 1_000_000.0) * model.output_cost_per_1m_usd
    return round(in_cost + out_cost, 8)


def log_structured_event(event: str, payload: dict[str, Any]) -> None:
    """Emit a single-line JSON log record suitable for CloudWatch Logs Insights."""
    record = {
        "timestamp": datetime.now(UTC).isoformat(),
        "event": event,
        **payload,
    }
    logger.info(json.dumps(record, default=str))


def log_trace(trace: HarnessTrace, *, invoice_id: str | None = None) -> None:
    payload = trace.to_dict()
    if invoice_id:
        payload["invoice_id"] = invoice_id
    log_structured_event("harness.run.complete", payload)
