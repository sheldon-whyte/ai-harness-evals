"""Tests for YAML harness and eval threshold configuration loading."""

from __future__ import annotations

from pathlib import Path

import pytest

from harness.config import load_eval_thresholds, load_harness_config

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_load_offline_routed_config() -> None:
    cfg = load_harness_config(REPO_ROOT / "configs" / "offline-routed.yaml")
    assert cfg.name == "offline-routed"
    assert cfg.provider == "offline"
    assert cfg.routing.enabled is True
    assert cfg.fast_model.model_id == "offline-fast-v1"
    assert cfg.strong_model.model_id == "offline-strong-v1"
    assert cfg.guardrails.enabled is False


def test_load_bedrock_configs_are_valid() -> None:
    for name in ("bedrock-nova-lite.yaml", "bedrock-haiku.yaml", "bedrock-routed.yaml"):
        cfg = load_harness_config(REPO_ROOT / "configs" / name)
        assert cfg.provider == "bedrock"
        assert cfg.region == "us-east-1"
        assert cfg.fast_model.model_id
        assert cfg.strong_model.model_id


def test_load_eval_thresholds() -> None:
    t = load_eval_thresholds(REPO_ROOT / "configs" / "eval-thresholds.yaml")
    assert 0.5 <= t.min_decision_accuracy <= 1.0
    assert 0.5 <= t.min_rubric_score <= 1.0
    assert t.max_p95_latency_ms > 0
    assert t.max_cost_per_1k_usd > 0


def test_missing_models_section_raises(tmp_path: Path) -> None:
    bad = tmp_path / "bad.yaml"
    bad.write_text("name: broken\nprovider: offline\n", encoding="utf-8")
    with pytest.raises(ValueError, match="models.fast"):
        load_harness_config(bad)
