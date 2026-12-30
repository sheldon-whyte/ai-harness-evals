"""Tests for the AWS Lambda HTTP API handler."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from harness import lambda_handler

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_health_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HARNESS_CONFIG", str(REPO_ROOT / "configs" / "offline-routed.yaml"))
    resp = lambda_handler.handler(
        {"requestContext": {"http": {"method": "GET", "path": "/health"}}},
        None,
    )
    assert resp["statusCode"] == 200
    body = json.loads(resp["body"])
    assert body["status"] == "ok"


def test_triage_endpoint_offline(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HARNESS_CONFIG", str(REPO_ROOT / "configs" / "offline-routed.yaml"))
    monkeypatch.setenv("HARNESS_DATA_DIR", str(REPO_ROOT / "data"))
    monkeypatch.setattr(lambda_handler, "_AGENT_CACHE", None)

    event = {
        "requestContext": {"http": {"method": "POST", "path": "/triage"}},
        "body": json.dumps(
            {
                "invoice_id": "INV-5001",
                "po_number": "PO-4003",
                "vendor": "Cascade Cold Chain Supply",
                "item_description": "Insulated thermal liners",
                "billed_qty": 250,
                "unit_price": 18.0,
                "total_amount": 4500.0,
                "invoice_date": "2026-11-20",
                "notes": "Standard net-30 invoice.",
            }
        ),
    }
    resp = lambda_handler.handler(event, None)
    assert resp["statusCode"] == 200
    body = json.loads(resp["body"])
    assert body["decision"]["decision"] == "approve"
    assert body["trace"]["provider"] == "offline"


def test_triage_endpoint_rejects_bad_json() -> None:
    resp = lambda_handler.handler(
        {"requestContext": {"http": {"method": "POST", "path": "/triage"}}, "body": "{bad"},
        None,
    )
    assert resp["statusCode"] == 400
