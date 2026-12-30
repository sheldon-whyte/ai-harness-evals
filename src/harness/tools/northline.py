"""Local JSON-backed mock tools for Northline Cargo AP 3-way matching."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from harness.tools.registry import ToolDefinition, ToolRegistry


def default_data_dir() -> Path:
    """Locate the repository data/ directory."""
    # src/harness/tools/northline.py -> repo_root/data
    candidate = Path(__file__).resolve().parents[3] / "data"
    if candidate.exists():
        return candidate
    return Path.cwd() / "data"


def build_northline_tools(data_dir: str | Path | None = None) -> ToolRegistry:
    """Register lookup_purchase_order, lookup_receipt, and lookup_invoice_history."""
    base = Path(data_dir) if data_dir else default_data_dir()

    po_rows: list[dict[str, Any]] = json.loads(
        (base / "purchase_orders.json").read_text(encoding="utf-8")
    )
    receipt_rows: list[dict[str, Any]] = json.loads(
        (base / "receipts.json").read_text(encoding="utf-8")
    )
    history_rows: list[dict[str, Any]] = json.loads(
        (base / "invoice_history.json").read_text(encoding="utf-8")
    )

    po_by_num = {row["po_number"]: row for row in po_rows}
    receipt_by_po = {row["po_number"]: row for row in receipt_rows}

    def lookup_purchase_order(args: dict[str, Any]) -> dict[str, Any]:
        po_number = str(args.get("po_number", "")).strip()
        po = po_by_num.get(po_number)
        if not po:
            return {"found": False, "po_number": po_number}
        return {"found": True, "purchase_order": po}

    def lookup_receipt(args: dict[str, Any]) -> dict[str, Any]:
        po_number = str(args.get("po_number", "")).strip()
        receipt = receipt_by_po.get(po_number)
        if not receipt:
            return {"found": False, "po_number": po_number}
        return {"found": True, "receipt": receipt}

    def lookup_invoice_history(args: dict[str, Any]) -> dict[str, Any]:
        invoice_id = str(args.get("invoice_id", "")).strip()
        po_number = str(args.get("po_number", "")).strip()
        matches = [
            row
            for row in history_rows
            if (invoice_id and row["invoice_id"] == invoice_id)
            or (po_number and row["po_number"] == po_number)
        ]
        return {"matches": matches, "count": len(matches)}

    registry = ToolRegistry()
    registry.register(
        ToolDefinition(
            name="lookup_purchase_order",
            description="Look up a Northline Cargo purchase order by PO number.",
            input_schema={
                "type": "object",
                "properties": {
                    "po_number": {
                        "type": "string",
                        "description": "Purchase order identifier, e.g. PO-4001.",
                    }
                },
                "required": ["po_number"],
            },
            handler=lookup_purchase_order,
        )
    )
    registry.register(
        ToolDefinition(
            name="lookup_receipt",
            description="Look up the warehouse goods receipt for a given PO number.",
            input_schema={
                "type": "object",
                "properties": {
                    "po_number": {
                        "type": "string",
                        "description": "Purchase order identifier, e.g. PO-4001.",
                    }
                },
                "required": ["po_number"],
            },
            handler=lookup_receipt,
        )
    )
    registry.register(
        ToolDefinition(
            name="lookup_invoice_history",
            description=(
                "Search previously paid or pending invoices by invoice_id or po_number "
                "to detect duplicate billing."
            ),
            input_schema={
                "type": "object",
                "properties": {
                    "invoice_id": {"type": "string", "description": "Invoice ID to check."},
                    "po_number": {"type": "string", "description": "PO number to check."},
                },
                "required": ["po_number"],
            },
            handler=lookup_invoice_history,
        )
    )
    return registry
