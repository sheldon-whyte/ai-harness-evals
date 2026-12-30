"""Abstract ModelProvider interface for pluggable LLM backends."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from harness.config import ModelSpec
from harness.models import ProviderResponse


class ModelProvider(ABC):
    """Minimal contract every model provider implements for the harness."""

    @abstractmethod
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
        """Send one Converse turn and return normalized text, tool uses, and token usage."""
