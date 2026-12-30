"""YAML configuration loader for models, routing, retries, guardrails, and eval thresholds."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class ModelSpec:
    model_id: str
    max_tokens: int = 768
    temperature: float = 0.0
    input_cost_per_1m_usd: float = 0.0
    output_cost_per_1m_usd: float = 0.0
    profile: str = "strong"  # Used by offline provider ("fast", "strong", "weak")


@dataclass(frozen=True)
class RoutingConfig:
    enabled: bool = False
    complex_amount_threshold: float = 10000.0
    complex_variance_pct: float = 5.0
    always_strong_keywords: tuple[str, ...] = (
        "duplicate",
        "dispute",
        "partial",
        "credit memo",
        "rush",
    )


@dataclass(frozen=True)
class RetryConfig:
    max_attempts: int = 3
    base_delay_ms: int = 300
    timeout_seconds: int = 30


@dataclass(frozen=True)
class GuardrailConfig:
    enabled: bool = False
    guardrail_id: str = ""
    guardrail_version: str = "DRAFT"


@dataclass(frozen=True)
class HarnessConfig:
    name: str
    provider: str  # "bedrock" or "offline"
    fast_model: ModelSpec
    strong_model: ModelSpec
    region: str = "us-east-1"
    description: str = ""
    routing: RoutingConfig = field(default_factory=RoutingConfig)
    retries: RetryConfig = field(default_factory=RetryConfig)
    guardrails: GuardrailConfig = field(default_factory=GuardrailConfig)


@dataclass(frozen=True)
class EvalThresholds:
    min_decision_accuracy: float = 0.90
    min_rubric_score: float = 0.85
    max_p95_latency_ms: float = 8000.0
    max_cost_per_1k_usd: float = 5.00


def _parse_model_spec(raw: dict[str, Any]) -> ModelSpec:
    return ModelSpec(
        model_id=str(raw["model_id"]),
        max_tokens=int(raw.get("max_tokens", 768)),
        temperature=float(raw.get("temperature", 0.0)),
        input_cost_per_1m_usd=float(raw.get("input_cost_per_1m_usd", 0.0)),
        output_cost_per_1m_usd=float(raw.get("output_cost_per_1m_usd", 0.0)),
        profile=str(raw.get("profile", "strong")),
    )


def load_harness_config(path: str | Path) -> HarnessConfig:
    cfg_path = Path(path)
    with cfg_path.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)

    if not isinstance(raw, dict):
        raise ValueError(f"Invalid harness config in {cfg_path}: expected a YAML mapping.")

    models = raw.get("models") or {}
    if "fast" not in models or "strong" not in models:
        raise ValueError(f"Config {cfg_path} must define both 'models.fast' and 'models.strong'.")

    routing_raw = raw.get("routing") or {}
    retries_raw = raw.get("retries") or {}
    guardrails_raw = raw.get("guardrails") or {}

    return HarnessConfig(
        name=str(raw.get("name", cfg_path.stem)),
        provider=str(raw.get("provider", "offline")).lower(),
        region=str(raw.get("region", "us-east-1")),
        description=str(raw.get("description", "")),
        fast_model=_parse_model_spec(models["fast"]),
        strong_model=_parse_model_spec(models["strong"]),
        routing=RoutingConfig(
            enabled=bool(routing_raw.get("enabled", False)),
            complex_amount_threshold=float(routing_raw.get("complex_amount_threshold", 10000.0)),
            complex_variance_pct=float(routing_raw.get("complex_variance_pct", 5.0)),
            always_strong_keywords=tuple(
                str(k).lower()
                for k in routing_raw.get(
                    "always_strong_keywords",
                    ["duplicate", "dispute", "partial", "credit memo", "rush"],
                )
            ),
        ),
        retries=RetryConfig(
            max_attempts=int(retries_raw.get("max_attempts", 3)),
            base_delay_ms=int(retries_raw.get("base_delay_ms", 300)),
            timeout_seconds=int(retries_raw.get("timeout_seconds", 30)),
        ),
        guardrails=GuardrailConfig(
            enabled=bool(guardrails_raw.get("enabled", False)),
            guardrail_id=str(guardrails_raw.get("guardrail_id", "")),
            guardrail_version=str(guardrails_raw.get("guardrail_version", "DRAFT")),
        ),
    )


def load_eval_thresholds(path: str | Path) -> EvalThresholds:
    cfg_path = Path(path)
    with cfg_path.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}

    return EvalThresholds(
        min_decision_accuracy=float(raw.get("min_decision_accuracy", 0.90)),
        min_rubric_score=float(raw.get("min_rubric_score", 0.85)),
        max_p95_latency_ms=float(raw.get("max_p95_latency_ms", 8000.0)),
        max_cost_per_1k_usd=float(raw.get("max_cost_per_1k_usd", 5.00)),
    )
