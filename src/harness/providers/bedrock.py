"""Amazon Bedrock Converse API provider with retries, timeouts, and guardrails."""

from __future__ import annotations

import time
from typing import Any

import boto3
from botocore.config import Config as BotoConfig
from botocore.exceptions import BotoCoreError, ClientError

from harness.config import ModelSpec, RetryConfig
from harness.models import ProviderResponse, ToolUseRequest
from harness.providers.base import ModelProvider

RETRYABLE_ERROR_CODES = frozenset(
    {
        "ThrottlingException",
        "TooManyRequestsException",
        "ServiceUnavailableException",
        "InternalServerException",
        "ModelTimeoutException",
    }
)


class BedrockConverseProvider(ModelProvider):
    """Model-agnostic Amazon Bedrock Converse API client."""

    def __init__(
        self,
        *,
        region: str = "us-east-1",
        retries: RetryConfig | None = None,
        client: Any | None = None,
    ) -> None:
        self._region = region
        self._retries = retries or RetryConfig()
        self._client = client

    def _get_client(self, timeout_seconds: int) -> Any:
        if self._client is not None:
            return self._client
        boto_cfg = BotoConfig(
            region_name=self._region,
            connect_timeout=min(10, timeout_seconds),
            read_timeout=timeout_seconds,
            retries={"max_attempts": 1},  # Harness owns retry/backoff logic
        )
        self._client = boto3.client("bedrock-runtime", config=boto_cfg)
        return self._client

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
        client = self._get_client(timeout_seconds)

        request: dict[str, Any] = {
            "modelId": model.model_id,
            "system": [{"text": system_prompt}],
            "messages": messages,
            "inferenceConfig": {
                "maxTokens": model.max_tokens,
                "temperature": model.temperature,
            },
        }
        if tool_config:
            request["toolConfig"] = tool_config
        if guardrail_config:
            request["guardrailConfig"] = guardrail_config

        last_error: Exception | None = None
        for attempt in range(1, self._retries.max_attempts + 1):
            start = time.perf_counter()
            try:
                raw = client.converse(**request)
                elapsed_ms = (time.perf_counter() - start) * 1000.0
                return self._parse_response(raw, elapsed_ms)
            except ClientError as exc:
                code = exc.response.get("Error", {}).get("Code", "")
                last_error = exc
                if code not in RETRYABLE_ERROR_CODES or attempt == self._retries.max_attempts:
                    raise
            except BotoCoreError as exc:
                last_error = exc
                if attempt == self._retries.max_attempts:
                    raise

            backoff_s = (self._retries.base_delay_ms / 1000.0) * (2 ** (attempt - 1))
            time.sleep(backoff_s)

        assert last_error is not None
        raise last_error

    @staticmethod
    def _parse_response(raw: dict[str, Any], elapsed_ms: float) -> ProviderResponse:
        message = raw.get("output", {}).get("message", {})
        content_blocks = message.get("content", [])

        text_parts: list[str] = []
        tool_uses: list[ToolUseRequest] = []
        for block in content_blocks:
            if "text" in block:
                text_parts.append(block["text"])
            elif "toolUse" in block:
                tu = block["toolUse"]
                tool_uses.append(
                    ToolUseRequest(
                        tool_use_id=str(tu["toolUseId"]),
                        name=str(tu["name"]),
                        tool_input=dict(tu.get("input", {})),
                    )
                )

        usage = raw.get("usage", {})
        guardrail_action = raw.get("trace", {}).get("guardrail", {}).get("action")

        return ProviderResponse(
            text="\n".join(text_parts).strip(),
            tool_uses=tool_uses,
            stop_reason=str(raw.get("stopReason", "end_turn")),
            input_tokens=int(usage.get("inputTokens", 0)),
            output_tokens=int(usage.get("outputTokens", 0)),
            latency_ms=round(elapsed_ms, 2),
            guardrail_action=guardrail_action,
            raw_assistant_message=message,
        )
