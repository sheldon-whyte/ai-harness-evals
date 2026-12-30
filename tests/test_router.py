"""Tests for the rule-based complexity router."""

from __future__ import annotations

from harness.config import RoutingConfig
from harness.models import Invoice
from harness.router import ComplexityRouter


def _sample_invoice(**overrides: object) -> Invoice:
    base = {
        "invoice_id": "INV-100",
        "po_number": "PO-4003",
        "vendor": "Cascade Cold Chain Supply",
        "item_description": "Insulated thermal liners",
        "billed_qty": 250,
        "unit_price": 18.0,
        "total_amount": 4500.0,
        "invoice_date": "2026-11-20",
        "notes": "Standard net-30 invoice.",
    }
    base.update(overrides)
    return Invoice.from_dict(base)


def test_routing_disabled_always_returns_fast() -> None:
    router = ComplexityRouter(RoutingConfig(enabled=False))
    decision = router.route(_sample_invoice(total_amount=50000.0, notes="open dispute"))
    assert decision.tier == "fast"
    assert decision.reason == "routing_disabled"


def test_simple_invoice_routes_to_fast() -> None:
    router = ComplexityRouter(RoutingConfig(enabled=True))
    decision = router.route(_sample_invoice())
    assert decision.tier == "fast"


def test_high_value_invoice_routes_to_strong() -> None:
    router = ComplexityRouter(RoutingConfig(enabled=True, complex_amount_threshold=10000.0))
    decision = router.route(_sample_invoice(total_amount=16200.0))
    assert decision.tier == "strong"
    assert "amount>=" in decision.reason


def test_keyword_invoice_routes_to_strong() -> None:
    router = ComplexityRouter(RoutingConfig(enabled=True))
    decision = router.route(_sample_invoice(notes="Vendor dispute over credit memo"))
    assert decision.tier == "strong"
    assert "keywords=" in decision.reason


def test_non_standard_po_routes_to_strong() -> None:
    router = ComplexityRouter(RoutingConfig(enabled=True))
    decision = router.route(_sample_invoice(po_number="PO-9999"))
    assert decision.tier == "strong"
    assert "non_standard_po" in decision.reason
