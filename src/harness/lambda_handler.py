"""AWS Lambda handler for API Gateway HTTP API v2 / Lambda Function URL."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

from harness.config import load_harness_config
from harness.invoice_agent import InvoiceExceptionAgent
from harness.models import Invoice

logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))

_AGENT_CACHE: InvoiceExceptionAgent | None = None


def _get_agent() -> InvoiceExceptionAgent:
    global _AGENT_CACHE  # noqa: PLW0603
    if _AGENT_CACHE is None:
        config_path = os.environ.get("HARNESS_CONFIG", "configs/bedrock-routed.yaml")
        data_dir = os.environ.get("HARNESS_DATA_DIR")
        cfg = load_harness_config(Path(config_path))
        _AGENT_CACHE = InvoiceExceptionAgent(cfg, data_dir=data_dir)
    return _AGENT_CACHE


def _response(status_code: int, body: dict[str, Any]) -> dict[str, Any]:
    return {
        "statusCode": status_code,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body),
    }


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """Handle GET /health and POST /triage requests."""
    del context
    http = event.get("requestContext", {}).get("http", {})
    method = http.get("method", event.get("httpMethod", "POST")).upper()
    path = http.get("path", event.get("rawPath", event.get("path", "/triage")))

    if method == "GET" and path.endswith("/health"):
        return _response(
            200,
            {
                "status": "ok",
                "config": os.environ.get("HARNESS_CONFIG", "configs/bedrock-routed.yaml"),
            },
        )

    raw_body = event.get("body", event)
    if isinstance(raw_body, str):
        try:
            payload = json.loads(raw_body)
        except json.JSONDecodeError:
            return _response(400, {"error": "Invalid JSON body."})
    elif isinstance(raw_body, dict):
        payload = raw_body
    else:
        return _response(400, {"error": "Request body must be a JSON object."})

    try:
        invoice = Invoice.from_dict(payload)
    except (KeyError, TypeError, ValueError) as exc:
        return _response(400, {"error": f"Invalid invoice payload: {exc}"})

    result = _get_agent().triage(invoice)
    return _response(200, result.to_dict())
