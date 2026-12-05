from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from app.services.cost_formula import ActionProbability

# Layer 1 privacy boundary (G6.4): these keys must NEVER reach any DecisionProvider
FORBIDDEN_LAYER1_KEYS: frozenset[str] = frozenset(
    {"error_context", "source_code", "traceback", "patched_code", "unified_diff"}
)


def sanitize_metadata_for_decision(payload: dict[str, Any]) -> dict[str, Any]:
    """Recursively strips source code and error tracebacks before sending context to Layer 1."""
    cleaned: dict[str, Any] = {}
    for key, value in payload.items():
        if key in FORBIDDEN_LAYER1_KEYS:
            continue
        if isinstance(value, dict):
            cleaned[key] = sanitize_metadata_for_decision(value)
        else:
            cleaned[key] = value
    return cleaned


@dataclass(frozen=True)
class PreFlightEvaluation:
    provider_name: str
    probs: dict[str, ActionProbability]
    sla_risk_score: float
    latency_ms: float
    output_tokens: int = 0


@dataclass(frozen=True)
class FailureEvaluation:
    provider_name: str
    is_code_error: bool
    confidence: float
    latency_ms: float
    output_tokens: int = 0


class DecisionProvider(Protocol):
    provider_name: str

    async def evaluate_pre_flight(self, metadata: dict[str, Any]) -> PreFlightEvaluation: ...

    async def evaluate_failure(self, metadata: dict[str, Any]) -> FailureEvaluation: ...
