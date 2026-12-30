"""Rule-based and complexity-scoring router between fast and strong model tiers."""

from __future__ import annotations

from harness.config import RoutingConfig
from harness.models import Invoice, RouteDecision


class ComplexityRouter:
    """Routes simple invoices to the fast/cheap model and complex ones to the strong model.

    When routing is disabled in config, every request uses the configured fast slot
    (which in single-model configs points to the same model as strong).
    """

    def __init__(self, config: RoutingConfig) -> None:
        self._config = config

    def route(self, invoice: Invoice) -> RouteDecision:
        if not self._config.enabled:
            return RouteDecision(tier="fast", reason="routing_disabled", complexity_score=0)

        reasons: list[str] = []
        score = 0

        if invoice.total_amount >= self._config.complex_amount_threshold:
            score += 2
            reasons.append(f"amount>={self._config.complex_amount_threshold:,.0f}")

        haystack = f"{invoice.notes} {invoice.invoice_id} {invoice.item_description}".lower()
        matched_keywords = [
            kw for kw in self._config.always_strong_keywords if kw in haystack
        ]
        if matched_keywords:
            score += 2
            reasons.append(f"keywords={','.join(matched_keywords)}")

        # Subtle signals that benefit from stronger reasoning:
        # re-issued/re-submitted invoice markers, revised pricing, subsidiary billing,
        # or non-standard PO prefixes.
        subtle_markers = (
            "resent",
            "re-issued",
            "re-submitted",
            "resend",
            "copy",
            "revised",
            "updated",
            "surcharge",
            "subsidiary",
            "portal",
            "emergency",
            "urgent",
            "backorder",
            "cap",
        )
        matched_subtle = [m for m in subtle_markers if m in haystack]
        if matched_subtle:
            score += 2
            reasons.append(f"signals={','.join(matched_subtle[:2])}")

        if not invoice.po_number.startswith("PO-4"):
            score += 2
            reasons.append("non_standard_po")

        if score >= 2:
            return RouteDecision(
                tier="strong",
                reason="; ".join(reasons),
                complexity_score=score,
            )

        return RouteDecision(
            tier="fast",
            reason="simple_standard_invoice",
            complexity_score=score,
        )
