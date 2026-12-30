"""Pluggable tool registry that formats Bedrock Converse toolConfig schemas."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    input_schema: dict[str, Any]
    handler: Callable[[dict[str, Any]], dict[str, Any]]


class ToolRegistry:
    """Stores callable tools and exports them in Bedrock Converse toolConfig format."""

    def __init__(self) -> None:
        self._tools: dict[str, ToolDefinition] = {}

    def register(self, tool: ToolDefinition) -> None:
        self._tools[tool.name] = tool

    def names(self) -> list[str]:
        return list(self._tools.keys())

    def to_bedrock_tool_config(self) -> dict[str, Any] | None:
        if not self._tools:
            return None
        return {
            "tools": [
                {
                    "toolSpec": {
                        "name": tool.name,
                        "description": tool.description,
                        "inputSchema": {"json": tool.input_schema},
                    }
                }
                for tool in self._tools.values()
            ]
        }

    def execute(self, name: str, tool_input: dict[str, Any]) -> dict[str, Any]:
        tool = self._tools.get(name)
        if tool is None:
            return {"error": f"Unknown tool: {name}"}
        try:
            return tool.handler(tool_input)
        except Exception as exc:  # noqa: BLE001
            return {"error": f"Tool '{name}' failed: {exc}"}
