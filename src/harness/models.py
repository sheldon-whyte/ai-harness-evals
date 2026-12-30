"""Core domain models for the harness and Northline Cargo invoice triage."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

DecisionType = Literal["approve", "hold", "route_to_human"]
ModelTier = Literal["fast", "strong"]


@dataclass(frozen=True)
class Invoice:
    invoice_id: str
    po_number: str
    vendor: str
    item_description: str
    billed_qty: int
    unit_price: float
    total_amount: float
    invoice_date: str
    notes: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Invoice:
        return cls(
            invoice_id=str(data["invoice_id"]),
            po_number=str(data["po_number"]),
            vendor=str(data["vendor"]),
            item_description=str(data["item_description"]),
            billed_qty=int(data["billed_qty"]),
            unit_price=float(data["unit_price"]),
            total_amount=float(data["total_amount"]),
            invoice_date=str(data["invoice_date"]),
            notes=str(data.get("notes", "")),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ToolUseRequest:
    tool_use_id: str
    name: str
    tool_input: dict[str, Any]


@dataclass(frozen=True)
class ProviderResponse:
    text: str
    tool_uses: list[ToolUseRequest] = field(default_factory=list)
    stop_reason: str = "end_turn"
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: float = 0.0
    guardrail_action: str | None = None
    raw_assistant_message: dict[str, Any] | None = None


@dataclass(frozen=True)
class RouteDecision:
    tier: ModelTier
    reason: str
    complexity_score: int


@dataclass
class HarnessTrace:
    trace_id: str
    config_name: str
    provider: str
    model_id: str
    tier: ModelTier
    route_reason: str
    api_calls: int = 0
    tool_calls: list[str] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: float = 0.0
    estimated_cost_usd: float = 0.0
    guardrail_action: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class TriageDecision:
    decision: DecisionType
    explanation: str
    exception_type: str = "none"
    confidence: float = 1.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class TriageResult:
    invoice_id: str
    decision: TriageDecision
    trace: HarnessTrace

    def to_dict(self) -> dict[str, Any]:
        return {
            "invoice_id": self.invoice_id,
            "decision": self.decision.to_dict(),
            "trace": self.trace.to_dict(),
        }
