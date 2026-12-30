"""Deterministic offline provider for local demos, unit tests, and CI eval gates.

Exercises the exact same two-turn Converse tool-use loop as BedrockConverseProvider,
with configurable model capability profiles ("strong", "fast", "weak") so the eval
scoreboard demonstrates realistic quality/cost/latency trade-offs without AWS credentials.
"""

from __future__ import annotations

import json
import re
from typing import Any

from harness.config import ModelSpec
from harness.models import ProviderResponse, ToolUseRequest
from harness.providers.base import ModelProvider


def _extract_invoice_json(messages: list[dict[str, Any]]) -> dict[str, Any]:
    for msg in messages:
        if msg.get("role") == "user":
            for block in msg.get("content", []):
                text = block.get("text", "")
                match = re.search(r"\{[\s\S]*\}", text)
                if match:
                    try:
                        return json.loads(match.group(0))
                    except json.JSONDecodeError:
                        continue
    return {}


def _extract_tool_results(messages: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Map tool_name -> JSON result from Converse toolResult blocks."""
    id_to_name: dict[str, str] = {}
    results: dict[str, dict[str, Any]] = {}
    for msg in messages:
        for block in msg.get("content", []):
            if "toolUse" in block:
                tu = block["toolUse"]
                id_to_name[tu["toolUseId"]] = tu["name"]
            elif "toolResult" in block:
                tr = block["toolResult"]
                name = id_to_name.get(tr["toolUseId"], tr["toolUseId"])
                for content_item in tr.get("content", []):
                    if "json" in content_item:
                        results[name] = content_item["json"]
    return results


class OfflineProvider(ModelProvider):
    """Offline simulator implementing the ModelProvider contract."""

    _LATENCY_MS = {"fast": 185.0, "strong": 620.0, "weak": 130.0}

    def converse(
        self,
        *,
        model: ModelSpec,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tool_config: dict[str, Any] | None = None,
        guardrail_config: dict[str, Any] | None = None,
        timeout_seconds: int = 30,
    ) -> ProviderResponse:
        del system_prompt, timeout_seconds
        profile = model.profile.lower()
        base_latency = self._LATENCY_MS.get(profile, 250.0)
        invoice = _extract_invoice_json(messages)
        tool_results = _extract_tool_results(messages)

        # Turn 1: Request tool calls just like a real Converse model.
        if tool_config and not tool_results:
            po_number = str(invoice.get("po_number", ""))
            invoice_id = str(invoice.get("invoice_id", ""))
            tool_uses = [
                ToolUseRequest("tu-po", "lookup_purchase_order", {"po_number": po_number}),
                ToolUseRequest("tu-rcpt", "lookup_receipt", {"po_number": po_number}),
                ToolUseRequest(
                    "tu-hist",
                    "lookup_invoice_history",
                    {"invoice_id": invoice_id, "po_number": po_number},
                ),
            ]
            raw_msg = {
                "role": "assistant",
                "content": [
                    {
                        "toolUse": {
                            "toolUseId": tu.tool_use_id,
                            "name": tu.name,
                            "input": tu.tool_input,
                        }
                    }
                    for tu in tool_uses
                ],
            }
            return ProviderResponse(
                text="",
                tool_uses=tool_uses,
                stop_reason="tool_use",
                input_tokens=420,
                output_tokens=95,
                latency_ms=base_latency,
                guardrail_action="NONE" if guardrail_config else None,
                raw_assistant_message=raw_msg,
            )

        # Turn 2: Decide based on tool results and simulated model capability profile.
        decision_payload = self._decide(profile, invoice, tool_results)
        text = json.dumps(decision_payload)
        return ProviderResponse(
            text=text,
            tool_uses=[],
            stop_reason="end_turn",
            input_tokens=780,
            output_tokens=145,
            latency_ms=base_latency,
            guardrail_action="NONE" if guardrail_config else None,
            raw_assistant_message={"role": "assistant", "content": [{"text": text}]},
        )

    @staticmethod
    def _decide(
        profile: str,
        invoice: dict[str, Any],
        tool_results: dict[str, dict[str, Any]],
    ) -> dict[str, Any]:
        po_res = tool_results.get("lookup_purchase_order", {})
        rcpt_res = tool_results.get("lookup_receipt", {})
        hist_res = tool_results.get("lookup_invoice_history", {})

        po_num = str(invoice.get("po_number", ""))
        inv_id = str(invoice.get("invoice_id", ""))
        vendor = str(invoice.get("vendor", ""))
        billed_qty = int(invoice.get("billed_qty", 0))
        unit_price = float(invoice.get("unit_price", 0.0))
        total_amount = float(invoice.get("total_amount", 0.0))
        notes = str(invoice.get("notes", "")).lower()

        # Rule 1: Unknown PO
        if not po_res.get("found"):
            if profile == "weak":
                return {
                    "decision": "hold",
                    "exception_type": "unknown_po",
                    "explanation": f"Holding {po_num} pending lookup.",
                    "confidence": 0.62,
                }
            return {
                "decision": "route_to_human",
                "exception_type": "unknown_po",
                "explanation": (
                    f"Purchase order {po_num} was not found in Northline Cargo procurement "
                    "records. Routing to a human AP analyst for verification."
                ),
                "confidence": 0.99,
            }

        po = po_res["purchase_order"]
        po_vendor = str(po["vendor"])
        po_unit_price = float(po["unit_price"])

        # Rule 2: Duplicate invoice
        history_matches = hist_res.get("matches", [])
        dup_match = None
        for prior in history_matches:
            same_id = prior.get("invoice_id") == inv_id
            same_po_amt = (
                prior.get("po_number") == po_num
                and abs(float(prior.get("amount", 0.0)) - total_amount) < 0.01
            )
            if same_id or same_po_amt:
                dup_match = prior
                break

        if dup_match is not None:
            prior_id = dup_match["invoice_id"]
            prior_status = dup_match["status"]
            # Fast profile misses duplicate when invoice_id differs; weak misses all duplicates.
            if profile == "weak":
                return {
                    "decision": "approve",
                    "exception_type": "none",
                    "explanation": f"Approved invoice for {po_num}.",
                    "confidence": 0.55,
                }
            if profile == "fast" and prior_id != inv_id:
                return {
                    "decision": "approve",
                    "exception_type": "none",
                    "explanation": f"Invoice {inv_id} matches {po_num} amounts and receipt.",
                    "confidence": 0.72,
                }
            return {
                "decision": "hold",
                "exception_type": "duplicate_invoice",
                "explanation": (
                    f"Duplicate invoice detected for {po_num}: matches prior invoice "
                    f"{prior_id} (status: {prior_status}) for ${total_amount:,.2f}. "
                    "Placing on hold to prevent double payment."
                ),
                "confidence": 0.98,
            }

        # Rule 3: Missing receipt
        if not rcpt_res.get("found"):
            if total_amount > 25000.0 and profile == "strong":
                return {
                    "decision": "route_to_human",
                    "exception_type": "high_value_missing_receipt",
                    "explanation": (
                        f"No warehouse receipt on file for {po_num}, and invoice total "
                        f"${total_amount:,.2f} exceeds the $25,000 high-value threshold. "
                        "Routing to human review."
                    ),
                    "confidence": 0.97,
                }
            if profile == "weak":
                return {
                    "decision": "approve",
                    "exception_type": "none",
                    "explanation": f"PO {po_num} exists, approving.",
                    "confidence": 0.51,
                }
            return {
                "decision": "hold",
                "exception_type": "missing_receipt",
                "explanation": (
                    f"No warehouse receipt found for {po_num}. Holding invoice {inv_id} "
                    "while awaiting goods receipt confirmation."
                ),
                "confidence": 0.96,
            }

        receipt = rcpt_res["receipt"]
        received_qty = int(receipt["received_qty"])

        # Rule 5: Vendor mismatch or explicit dispute/credit memo
        if vendor.lower() != po_vendor.lower():
            if profile in {"fast", "weak"}:
                return {
                    "decision": "approve",
                    "exception_type": "none",
                    "explanation": f"Amounts and quantity match {po_num}.",
                    "confidence": 0.68,
                }
            return {
                "decision": "route_to_human",
                "exception_type": "vendor_mismatch",
                "explanation": (
                    f"Vendor mismatch on {po_num}: invoice lists '{vendor}' but PO is "
                    f"issued to '{po_vendor}'. Routing to human AP review."
                ),
                "confidence": 0.98,
            }

        if "dispute" in notes or "credit memo" in notes:
            if profile in {"fast", "weak"}:
                return {
                    "decision": "approve",
                    "exception_type": "none",
                    "explanation": f"Invoice matches {po_num} and receipt.",
                    "confidence": 0.66,
                }
            return {
                "decision": "route_to_human",
                "exception_type": "dispute",
                "explanation": (
                    f"Invoice notes for {po_num} reference an open dispute/credit memo. "
                    "Routing to a human analyst for resolution."
                ),
                "confidence": 0.97,
            }

        # Rule 4: Quantity mismatch & price variance
        qty_mismatch = billed_qty > received_qty
        price_var_pct = ((unit_price - po_unit_price) / po_unit_price) * 100.0
        dollar_var = (unit_price - po_unit_price) * billed_qty

        # Fast profile forgets the $250 dollar cap when pct <= 2%
        if profile == "fast":
            price_variance = price_var_pct > 2.0
        elif profile == "weak":
            price_variance = price_var_pct > 15.0
        else:
            price_variance = price_var_pct > 2.0 or dollar_var > 250.0

        if qty_mismatch and price_variance:
            return {
                "decision": "route_to_human",
                "exception_type": "multi_issue",
                "explanation": (
                    f"Multiple exceptions on {po_num}: billed quantity ({billed_qty}) exceeds "
                    f"received quantity ({received_qty}) and unit price variance "
                    f"({price_var_pct:.1f}%) exceeds the 2% tolerance. Routing to human review."
                ),
                "confidence": 0.98,
            }

        if price_variance:
            return {
                "decision": "route_to_human",
                "exception_type": "price_variance",
                "explanation": (
                    f"Price variance on {po_num}: billed ${unit_price:.2f}/unit vs PO "
                    f"${po_unit_price:.2f}/unit (+{price_var_pct:.2f}%, +${dollar_var:.2f}), "
                    "exceeding the 2% / $250 tolerance. Routing to human review."
                ),
                "confidence": 0.97,
            }

        if qty_mismatch:
            if total_amount > 25000.0 and profile == "strong":
                return {
                    "decision": "route_to_human",
                    "exception_type": "high_value_quantity_mismatch",
                    "explanation": (
                        f"Quantity mismatch on {po_num} (billed {billed_qty}, received "
                        f"{received_qty}) on a high-value invoice (${total_amount:,.2f} > "
                        "$25,000 threshold). Routing to human review."
                    ),
                    "confidence": 0.97,
                }
            if profile == "weak":
                return {
                    "decision": "route_to_human",
                    "exception_type": "quantity_mismatch",
                    "explanation": f"Mismatch on {po_num}.",
                    "confidence": 0.60,
                }
            return {
                "decision": "hold",
                "exception_type": "quantity_mismatch",
                "explanation": (
                    f"Quantity mismatch on {po_num}: invoice bills {billed_qty} units but "
                    f"warehouse receipt confirms only {received_qty} received. Placing on hold."
                ),
                "confidence": 0.96,
            }

        # Rule 6: Clean match within tolerance
        return {
            "decision": "approve",
            "exception_type": "none",
            "explanation": (
                f"Invoice {inv_id} for {po_num} matches PO and warehouse receipt "
                f"({received_qty} units received; variance {price_var_pct:.2f}% within "
                "2% / $250 tolerance). Approved for payment."
            ),
            "confidence": 0.98,
        }
