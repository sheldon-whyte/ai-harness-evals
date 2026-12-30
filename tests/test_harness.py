"""Tests for the Harness runner, guardrails hook, and Bedrock retry logic."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from botocore.exceptions import ClientError

from harness.config import GuardrailConfig, RetryConfig, load_harness_config
from harness.guardrails import build_guardrail_params
from harness.invoice_agent import InvoiceExceptionAgent, parse_triage_decision
from harness.models import Invoice
from harness.providers.bedrock import BedrockConverseProvider

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_guardrails_disabled_returns_none() -> None:
    assert build_guardrail_params(GuardrailConfig(enabled=False)) is None


def test_guardrails_enabled_builds_converse_block() -> None:
    params = build_guardrail_params(
        GuardrailConfig(enabled=True, guardrail_id="gr-123", guardrail_version="1")
    )
    assert params == {
        "guardrailIdentifier": "gr-123",
        "guardrailVersion": "1",
        "trace": "enabled",
    }


def test_guardrails_enabled_without_id_raises() -> None:
    with pytest.raises(ValueError, match="guardrail_id"):
        build_guardrail_params(GuardrailConfig(enabled=True, guardrail_id=""))


def test_invoice_agent_runs_tools_and_emits_trace() -> None:
    cfg = load_harness_config(REPO_ROOT / "configs" / "offline-routed.yaml")
    agent = InvoiceExceptionAgent(cfg)
    invoice = Invoice(
        invoice_id="INV-5001",
        po_number="PO-4003",
        vendor="Cascade Cold Chain Supply",
        item_description="Insulated thermal liners",
        billed_qty=250,
        unit_price=18.0,
        total_amount=4500.0,
        invoice_date="2026-11-20",
        notes="Standard net-30 invoice.",
    )
    result = agent.triage(invoice, emit_log=False)
    assert result.decision.decision == "approve"
    assert result.trace.api_calls == 2
    assert "lookup_purchase_order" in result.trace.tool_calls
    assert "lookup_receipt" in result.trace.tool_calls
    assert result.trace.estimated_cost_usd > 0


def test_parse_triage_decision_handles_fenced_and_invalid_json() -> None:
    fenced = '{"decision": "hold", "explanation": "Duplicate", "exception_type": "dup"}'
    parsed = parse_triage_decision(fenced)
    assert parsed.decision == "hold"

    fallback = parse_triage_decision("Not JSON at all")
    assert fallback.decision == "route_to_human"
    assert fallback.exception_type == "parse_error"


def test_bedrock_provider_retries_on_throttling() -> None:
    calls = {"n": 0}

    class FakeBedrockClient:
        def converse(self, **kwargs: Any) -> dict[str, Any]:
            del kwargs
            calls["n"] += 1
            if calls["n"] == 1:
                raise ClientError(
                    {"Error": {"Code": "ThrottlingException", "Message": "Slow down"}},
                    "Converse",
                )
            return {
                "output": {"message": {"role": "assistant", "content": [{"text": "ok"}]}},
                "stopReason": "end_turn",
                "usage": {"inputTokens": 100, "outputTokens": 20},
            }

    cfg = load_harness_config(REPO_ROOT / "configs" / "bedrock-nova-lite.yaml")
    provider = BedrockConverseProvider(
        region="us-east-1",
        retries=RetryConfig(max_attempts=3, base_delay_ms=1, timeout_seconds=5),
        client=FakeBedrockClient(),
    )
    resp = provider.converse(
        model=cfg.fast_model,
        system_prompt="test",
        messages=[{"role": "user", "content": [{"text": "hi"}]}],
    )
    assert calls["n"] == 2
    assert resp.text == "ok"
    assert resp.input_tokens == 100
