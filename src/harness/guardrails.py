"""Optional Amazon Bedrock Guardrails hook (off by default)."""

from __future__ import annotations

from typing import Any

from harness.config import GuardrailConfig


def build_guardrail_params(config: GuardrailConfig) -> dict[str, Any] | None:
    """Return the Bedrock Converse guardrailConfig block when enabled."""
    if not config.enabled:
        return None
    if not config.guardrail_id:
        raise ValueError(
            "Guardrails are enabled in config, but 'guardrails.guardrail_id' is empty."
        )
    return {
        "guardrailIdentifier": config.guardrail_id,
        "guardrailVersion": config.guardrail_version,
        "trace": "enabled",
    }
