"""Tests for Northline Cargo JSON-backed tools and Bedrock toolConfig export."""

from __future__ import annotations

from harness.tools.northline import build_northline_tools


def test_tool_registry_exports_bedrock_schema() -> None:
    registry = build_northline_tools()
    assert set(registry.names()) == {
        "lookup_purchase_order",
        "lookup_receipt",
        "lookup_invoice_history",
    }
    tool_cfg = registry.to_bedrock_tool_config()
    assert tool_cfg is not None
    assert len(tool_cfg["tools"]) == 3
    for item in tool_cfg["tools"]:
        assert "toolSpec" in item
        assert "inputSchema" in item["toolSpec"]


def test_lookup_purchase_order_found_and_missing() -> None:
    registry = build_northline_tools()
    found = registry.execute("lookup_purchase_order", {"po_number": "PO-4001"})
    assert found["found"] is True
    assert found["purchase_order"]["vendor"] == "Harborline Packaging Co."

    missing = registry.execute("lookup_purchase_order", {"po_number": "PO-9999"})
    assert missing["found"] is False


def test_lookup_receipt_found_and_missing() -> None:
    registry = build_northline_tools()
    found = registry.execute("lookup_receipt", {"po_number": "PO-4005"})
    assert found["found"] is True
    assert found["receipt"]["received_qty"] == 8

    missing = registry.execute("lookup_receipt", {"po_number": "PO-4007"})
    assert missing["found"] is False


def test_lookup_invoice_history_finds_duplicate() -> None:
    registry = build_northline_tools()
    res = registry.execute(
        "lookup_invoice_history", {"invoice_id": "INV-9001", "po_number": "PO-4001"}
    )
    assert res["count"] >= 1
    assert res["matches"][0]["status"] == "paid"
