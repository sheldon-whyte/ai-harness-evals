"""Core model-agnostic AI Harness.

Owns prompts, tool execution, complexity routing, optional Bedrock Guardrails,
retries/timeouts (via provider), and structured tracing of tokens, latency, and cost.
"""

from __future__ import annotations

import time
import uuid
from typing import Any

from harness.config import HarnessConfig, ModelSpec
from harness.guardrails import build_guardrail_params
from harness.models import HarnessTrace, Invoice
from harness.providers.base import ModelProvider
from harness.providers.bedrock import BedrockConverseProvider
from harness.providers.offline import OfflineProvider
from harness.router import ComplexityRouter
from harness.telemetry import estimate_cost_usd, log_trace
from harness.tools.registry import ToolRegistry


def build_provider(config: HarnessConfig) -> ModelProvider:
    if config.provider == "bedrock":
        return BedrockConverseProvider(region=config.region, retries=config.retries)
    if config.provider == "offline":
        return OfflineProvider()
    raise ValueError(f"Unsupported provider '{config.provider}'. Use 'bedrock' or 'offline'.")


class Harness:
    """Single entry point between application code and any configured LLM."""

    def __init__(
        self,
        config: HarnessConfig,
        *,
        tools: ToolRegistry | None = None,
        provider: ModelProvider | None = None,
        max_tool_turns: int = 5,
    ) -> None:
        self.config = config
        self._tools = tools or ToolRegistry()
        self._provider = provider or build_provider(config)
        self._router = ComplexityRouter(config.routing)
        self._max_tool_turns = max_tool_turns

    def select_model(self, invoice: Invoice) -> tuple[ModelSpec, str, str]:
        route = self._router.route(invoice)
        model = self.config.strong_model if route.tier == "strong" else self.config.fast_model
        return model, route.tier, route.reason

    def run(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        invoice: Invoice,
        emit_log: bool = True,
    ) -> tuple[str, HarnessTrace]:
        """Execute a complete tool-augmented conversation and return (final_text, trace)."""
        model, tier, route_reason = self.select_model(invoice)
        guardrail_cfg = build_guardrail_params(self.config.guardrails)
        tool_cfg = self._tools.to_bedrock_tool_config()

        trace = HarnessTrace(
            trace_id=uuid.uuid4().hex[:12],
            config_name=self.config.name,
            provider=self.config.provider,
            model_id=model.model_id,
            tier=tier,  # type: ignore[arg-type]
            route_reason=route_reason,
        )

        messages: list[dict[str, Any]] = [
            {"role": "user", "content": [{"text": user_prompt}]}
        ]

        start_wall = time.perf_counter()
        final_text = ""

        for _turn in range(self._max_tool_turns):
            response = self._provider.converse(
                model=model,
                system_prompt=system_prompt,
                messages=messages,
                tool_config=tool_cfg,
                guardrail_config=guardrail_cfg,
                timeout_seconds=self.config.retries.timeout_seconds,
            )

            trace.api_calls += 1
            trace.input_tokens += response.input_tokens
            trace.output_tokens += response.output_tokens
            if self.config.provider == "offline":
                # Preserve simulated per-turn latency for realistic offline scoreboards
                trace.latency_ms += response.latency_ms
            if response.guardrail_action:
                trace.guardrail_action = response.guardrail_action

            if not response.tool_uses:
                final_text = response.text
                break

            assistant_msg = response.raw_assistant_message or {
                "role": "assistant",
                "content": [
                    {
                        "toolUse": {
                            "toolUseId": tu.tool_use_id,
                            "name": tu.name,
                            "input": tu.tool_input,
                        }
                    }
                    for tu in response.tool_uses
                ],
            }
            messages.append(assistant_msg)

            tool_result_blocks: list[dict[str, Any]] = []
            for tu in response.tool_uses:
                trace.tool_calls.append(tu.name)
                result_data = self._tools.execute(tu.name, tu.tool_input)
                tool_result_blocks.append(
                    {
                        "toolResult": {
                            "toolUseId": tu.tool_use_id,
                            "content": [{"json": result_data}],
                            "status": "error" if "error" in result_data else "success",
                        }
                    }
                )
            messages.append({"role": "user", "content": tool_result_blocks})

        if self.config.provider != "offline":
            trace.latency_ms = round((time.perf_counter() - start_wall) * 1000.0, 2)
        else:
            trace.latency_ms = round(trace.latency_ms, 2)

        trace.estimated_cost_usd = estimate_cost_usd(
            trace.input_tokens, trace.output_tokens, model
        )

        if emit_log:
            log_trace(trace, invoice_id=invoice.invoice_id)

        return final_text, trace
