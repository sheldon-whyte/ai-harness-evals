"""Northline Cargo vendor invoice exceptions agent built on top of the Harness.

Notice that this module never imports boto3 or calls any model directly.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from harness.config import HarnessConfig
from harness.models import Invoice, TriageDecision, TriageResult
from harness.providers.base import ModelProvider
from harness.runner import Harness
from harness.tools.northline import build_northline_tools

SYSTEM_PROMPT = """You are the Accounts Payable Invoice Exceptions Agent for Northline Cargo, a freight and logistics company.

Your job is to triage an incoming vendor invoice by calling the available tools to verify:
1. lookup_purchase_order(po_number)
2. lookup_receipt(po_number)
3. lookup_invoice_history(invoice_id, po_number)

Call all three tools first before deciding. Then apply Northline Cargo's AP Triage Policy strictly in this order:
- Rule 1 (Unknown PO): If the PO is not found, decide "route_to_human".
- Rule 2 (Duplicate Invoice): If invoice history shows a prior paid or pending invoice with the same invoice_id OR same po_number and same amount (within $0.01), decide "hold" and cite the prior invoice_id.
- Rule 3 (Missing Receipt): If no warehouse receipt is on file for the PO, decide "hold" when total_amount <= $25,000, or "route_to_human" when total_amount > $25,000.
- Rule 4 (Vendor Mismatch or Dispute): If the invoice vendor does not match the PO vendor, or the invoice notes mention an open dispute or credit memo, decide "route_to_human".
- Rule 5 (Price Variance & Quantity Mismatch):
  * Price variance exists if billed unit_price exceeds PO unit_price by more than 2.0% OR total dollar variance exceeds $250.
  * Quantity mismatch exists if billed_qty exceeds received_qty.
  * If BOTH price variance and quantity mismatch exist -> "route_to_human".
  * If price variance exists -> "route_to_human".
  * If quantity mismatch exists alone -> "hold" when total_amount <= $25,000, or "route_to_human" when total_amount > $25,000.
- Rule 6 (Clean Match): Otherwise (PO found, vendor matches, not duplicate, receipt exists, billed_qty <= received_qty, price variance <= 2% and <= $250, no dispute), decide "approve".

Return ONLY a single JSON object with keys:
{
  "decision": "approve" | "hold" | "route_to_human",
  "exception_type": "<short snake_case label or none>",
  "explanation": "<2-3 concise sentences citing the PO number, key numbers, and policy rule>",
  "confidence": <0.0 to 1.0>
}
"""

VALID_DECISIONS = {"approve", "hold", "route_to_human"}


def parse_triage_decision(raw_text: str) -> TriageDecision:
    """Extract and validate a TriageDecision JSON payload from model output."""
    cleaned = raw_text.strip()
    fence = chr(96) * 3
    if cleaned.startswith(fence):
        cleaned = re.sub(r"^" + fence + r"(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*" + fence + r"$", "", cleaned)

    match = re.search(r"\{[\s\S]*\}", cleaned)
    if not match:
        return TriageDecision(
            decision="route_to_human",
            exception_type="parse_error",
            explanation=f"Model returned non-JSON output; routing to human. Raw: {cleaned[:160]}",
            confidence=0.0,
        )

    try:
        data: dict[str, Any] = json.loads(match.group(0))
    except json.JSONDecodeError:
        return TriageDecision(
            decision="route_to_human",
            exception_type="parse_error",
            explanation=f"Model returned invalid JSON; routing to human. Raw: {cleaned[:160]}",
            confidence=0.0,
        )

    decision = str(data.get("decision", "route_to_human")).strip().lower()
    if decision not in VALID_DECISIONS:
        decision = "route_to_human"

    return TriageDecision(
        decision=decision,  # type: ignore[arg-type]
        explanation=str(data.get("explanation", "")).strip(),
        exception_type=str(data.get("exception_type", "unknown")).strip(),
        confidence=float(data.get("confidence", 0.5)),
    )


class InvoiceExceptionAgent:
    """Northline Cargo AP invoice triage agent powered by Harness."""

    def __init__(
        self,
        config: HarnessConfig,
        *,
        data_dir: str | Path | None = None,
        provider: ModelProvider | None = None,
    ) -> None:
        tools = build_northline_tools(data_dir=data_dir)
        self._harness = Harness(config, tools=tools, provider=provider)

    def triage(self, invoice: Invoice, *, emit_log: bool = True) -> TriageResult:
        user_prompt = (
            "Triage the following Northline Cargo vendor invoice using your tools and return "
            "the JSON decision object:\n\n"
            f"{json.dumps(invoice.to_dict(), indent=2)}"
        )
        raw_text, trace = self._harness.run(
            system_prompt=SYSTEM_PROMPT,
            user_prompt=user_prompt,
            invoice=invoice,
            emit_log=emit_log,
        )
        decision = parse_triage_decision(raw_text)
        return TriageResult(invoice_id=invoice.invoice_id, decision=decision, trace=trace)
