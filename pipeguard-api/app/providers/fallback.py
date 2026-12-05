from __future__ import annotations

import difflib
import math
import time
from typing import Any

from app.providers.base import (
    FailureEvaluation,
    PreFlightEvaluation,
    sanitize_metadata_for_decision,
)
from app.providers.repair_providers import RawPatchOutput
from app.services.cost_formula import TIER_ORDER, TIER_SPEED_FACTOR, ActionProbability

_CODE_ERROR_TYPES = {"SCHEMA_DRIFT", "SQL_ERROR", "OOM_ERROR"}
_CRIT_BASE_RISK: dict[str, float] = {
    "deferrable": 1.2,
    "low": 2.4,
    "medium": 4.6,
    "high": 6.8,
    "critical": 8.2,
}


def _step_tier(tier: str, delta: int) -> str:
    idx = TIER_ORDER.index(tier) if tier in TIER_ORDER else 2
    return TIER_ORDER[max(0, min(len(TIER_ORDER) - 1, idx + delta))]


def _sigmoid_breach(ratio: float) -> float:
    # ratio = projected_duration / deadline_sec; ratio >= 1.0 implies SLA breach risk
    raw = 1.0 / (1.0 + math.exp(-7.5 * (ratio - 1.02)))
    return round(max(0.02, min(0.98, raw)), 4)


class HeuristicDecisionProvider:
    """Offline metadata-only fallback used only when GEMINI_API_KEY is unset."""

    provider_name = "heuristic-fallback"

    async def evaluate_pre_flight(self, metadata: dict[str, Any]) -> PreFlightEvaluation:
        t0 = time.perf_counter()
        safe = sanitize_metadata_for_decision(metadata)
        compute = safe.get("compute") or {}
        telemetry = safe.get("telemetry") or {}
        sla = safe.get("sla") or {}

        current_tier = str(compute.get("current_tier", "md-8vcpu"))
        avg_dur = float(compute.get("avg_duration_sec", 600))
        vol_mult = max(float(telemetry.get("volume_multiplier", 1.0)), 0.1)
        deadline_sec = max(float(sla.get("deadline_minutes", 60)) * 60.0, 60.0)
        criticality = str(sla.get("business_criticality", "low"))

        base_speed = TIER_SPEED_FACTOR.get(current_tier, 1.0)
        down_speed = TIER_SPEED_FACTOR[_step_tier(current_tier, -1)] / base_speed
        up_speed = TIER_SPEED_FACTOR[_step_tier(current_tier, +1)] / base_speed

        run_dur = avg_dur * vol_mult
        ratios = {
            "RUN_NOW": run_dur / deadline_sec,
            "DEFER": (run_dur + 3600.0) / deadline_sec,
            "DOWNGRADE": (run_dur / down_speed) / deadline_sec,
            "SCALE_UP": (run_dur / up_speed) / deadline_sec,
        }

        probs = {
            action: ActionProbability(
                breach_prob=_sigmoid_breach(ratio),
                confidence=0.93 if criticality != "low" else 0.91,
            )
            for action, ratio in ratios.items()
        }

        base_risk = _CRIT_BASE_RISK.get(criticality, 2.4)
        pressure_bonus = 1.2 if ratios["RUN_NOW"] > 1.0 else (0.5 if vol_mult >= 2.0 else 0.0)
        sla_risk = round(min(10.0, max(0.0, base_risk + pressure_bonus)), 2)

        return PreFlightEvaluation(
            provider_name=self.provider_name,
            probs=probs,
            sla_risk_score=sla_risk,
            latency_ms=round((time.perf_counter() - t0) * 1000.0 + 1.5, 2),
            output_tokens=0,
        )

    async def evaluate_failure(self, metadata: dict[str, Any]) -> FailureEvaluation:
        t0 = time.perf_counter()
        safe = sanitize_metadata_for_decision(metadata)
        event_type = str(safe.get("event_type", ""))
        is_code = event_type in _CODE_ERROR_TYPES
        return FailureEvaluation(
            provider_name=self.provider_name,
            is_code_error=is_code,
            confidence=0.93 if is_code else 0.88,
            latency_ms=round((time.perf_counter() - t0) * 1000.0 + 1.2, 2),
            output_tokens=0,
        )


class DeterministicFallbackRepairProvider:
    """Offline fallback repair provider used when OPENROUTER_API_KEY is unset.

    Applies deterministic schema_diff column renames so real dbt-duckdb verification
    can pass on valid schema-drift cases and fail cleanly on unresolvable SQL errors.
    """

    def __init__(self, provider_id: str, model_name: str, local_only_code: bool = False) -> None:
        self.provider_id = provider_id
        self.model_name = model_name
        self.local_only_code = local_only_code

    async def generate_patch(self, repair_context: dict[str, Any]) -> RawPatchOutput:
        t0 = time.perf_counter()
        err = repair_context.get("error_context") or {}
        file_path = str(err.get("file_path", "models/unknown.sql"))
        source = str(err.get("source_code", ""))
        schema_diff = err.get("schema_diff") or {}
        renamed: dict[str, str] = schema_diff.get("renamed_columns") or {}

        patched = source
        applied_renames: list[str] = []
        for old_col, new_col in renamed.items():
            if old_col and new_col and old_col in patched:
                patched = patched.replace(old_col, new_col)
                applied_renames.append(f"{old_col} -> {new_col}")

        if applied_renames:
            table_name = schema_diff.get("table_name", "upstream")
            root_cause = f"Upstream '{table_name}' schema drift renamed column(s): {', '.join(applied_renames)}."
            summary = f"Update {file_path} column reference(s): {', '.join(applied_renames)}."
        else:
            root_cause = f"Unresolved error in {file_path}: {str(err.get('traceback', '')).splitlines()[:1]}"
            summary = f"Unable to deterministically repair {file_path}; submitting unmodified query to sandbox."

        diff = "".join(
            difflib.unified_diff(
                source.splitlines(keepends=True),
                patched.splitlines(keepends=True),
                fromfile=f"a/{file_path}",
                tofile=f"b/{file_path}",
            )
        )
        return RawPatchOutput(
            repair_provider=self.provider_id,
            root_cause=root_cause,
            summary=summary,
            unified_diff=diff or f"--- a/{file_path}\n+++ b/{file_path}\n",
            patched_code=patched,
            generation_latency_ms=round((time.perf_counter() - t0) * 1000.0 + 2.0, 2),
        )

    async def compile_policy(self, natural_language_rule: str) -> dict[str, Any]:
        raise RuntimeError("OPENROUTER_API_KEY is not configured; using deterministic policy compiler")
