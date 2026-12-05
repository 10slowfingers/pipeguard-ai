from __future__ import annotations

import hmac
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Header, HTTPException, Request, Response, status

from app.schemas.events import (
    ActionCostBreakdown,
    DecisionResult,
    DirectivesOut,
    EventDecisionResponse,
    PipelineEvent,
    PolicyOverrideOut,
)
from app.services.cost_formula import CostFormulaInput, evaluate_cost_formula
from app.services.policy_gate import evaluate_policy_gate

router = APIRouter(prefix="/api/v1", tags=["events"])


def _verify_ingest_key(request: Request, x_pipeguard_key: str | None) -> None:
    expected: str = request.app.state.ingest_key
    if not expected:
        return
    if not x_pipeguard_key or not hmac.compare_digest(x_pipeguard_key, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-PipeGuard-Key",
        )


async def _process_event(request: Request, event: PipelineEvent) -> tuple[EventDecisionResponse, bool]:
    state = request.app.state
    idem_key = event.resolved_idempotency_key()

    # ponytail: in-memory idempotency/event store (ceiling ~10k events in single process);
    # swap for PostgreSQL repository backed by events.idempotency_key UNIQUE in DB wiring step.
    cached: EventDecisionResponse | None = state.decisions_by_key.get(idem_key)
    if cached is not None:
        return cached, True

    # Enrich untagged or dbt-backed events from manifest.json lineage inheritance
    enriched = event.model_copy(deep=True)
    enriched.idempotency_key = idem_key
    if enriched.dbt_model and state.lineage_resolver is not None:
        meta = state.lineage_resolver.resolve_model(enriched.dbt_model)
        if meta.tier != "low" or meta.breach_cost_per_hour > 0 or meta.inherited_from:
            enriched.sla.business_criticality = meta.tier  # type: ignore[assignment]
            enriched.sla.breach_cost_per_hour = meta.breach_cost_per_hour
            enriched.sla.inherited_from = meta.inherited_from
            if meta.sla and not enriched.sla.sla_clock_utc:
                enriched.sla.sla_clock_utc = meta.sla
            if meta.downstream_consumers and not enriched.sla.downstream_consumers:
                enriched.sla.downstream_consumers = list(meta.downstream_consumers)
            if enriched.domain == "core_etl" and meta.domain:
                enriched.domain = meta.domain

    decision_id = uuid4()
    policy_engine = state.policy_engine
    autonomy_mode: str = state.autonomy_mode
    threshold: float = state.confidence_threshold
    now = datetime.now(timezone.utc)

    # Layer 1 decision call with strict fail-open guard (G1.4)
    try:
        provider = state.decision_provider
        if enriched.hook_phase == "on_failure":
            fail_eval = await provider.evaluate_failure(enriched.model_dump(mode="json"))
            action = "REPAIR_CODE" if fail_eval.is_code_error else "ASK_HUMAN"
            gate = evaluate_policy_gate(
                decision_id=str(decision_id),
                autonomy_mode=autonomy_mode,
                proposed_action=action,
                current_tier=enriched.compute.current_tier,
                target_tier=enriched.compute.current_tier,
                defer_minutes=None,
                sla_risk_score=9.0 if enriched.sla.business_criticality == "critical" else 5.0,
                confidence=fail_eval.confidence,
                confidence_threshold=threshold,
            )
            decision = DecisionResult(
                decision_id=decision_id,
                event_id=enriched.event_id,
                decision_provider=fail_eval.provider_name,
                action=gate.action,  # type: ignore[arg-type]
                sla_risk_score=9.0 if enriched.sla.business_criticality == "critical" else 5.0,
                confidence=fail_eval.confidence,
                latency_ms=fail_eval.latency_ms,
                output_tokens=fail_eval.output_tokens,
                autonomy_mode=autonomy_mode,  # type: ignore[arg-type]
                execution_status=gate.execution_status,  # type: ignore[arg-type]
                policy_version_sha=policy_engine.version_sha,
                cost_breakdown=[],
                policy_override=None,
                directives=DirectivesOut(**asdict(gate.directives)),
                estimated_cost_delta_usd=0.0,
                rationale_factors=[f"on_failure:is_code_error={fail_eval.is_code_error}"],
                created_at=now,
            )
        else:
            eval_out = await provider.evaluate_pre_flight(enriched.model_dump(mode="json"))
            formula = evaluate_cost_formula(
                CostFormulaInput(
                    current_tier=enriched.compute.current_tier,
                    avg_duration_sec=enriched.compute.avg_duration_sec,
                    volume_multiplier=enriched.telemetry.volume_multiplier,
                    deadline_minutes=enriched.sla.deadline_minutes,
                    breach_cost_per_hour=enriched.sla.breach_cost_per_hour,
                    probs=eval_out.probs,
                )
            )
            policy_out = policy_engine.apply(
                formula=formula,
                domain=enriched.domain,
                occurred_at=enriched.timestamp,
                deadline_minutes=enriched.sla.deadline_minutes,
                avg_duration_sec=enriched.compute.avg_duration_sec,
                volume_multiplier=enriched.telemetry.volume_multiplier,
            )
            gate = evaluate_policy_gate(
                decision_id=str(decision_id),
                autonomy_mode=autonomy_mode,
                proposed_action=policy_out.final_action,
                current_tier=enriched.compute.current_tier,
                target_tier=policy_out.target_tier,
                defer_minutes=policy_out.defer_minutes,
                sla_risk_score=eval_out.sla_risk_score,
                confidence=formula.confidence,
                confidence_threshold=threshold,
            )
            rationale = [
                f"formula_winner:{formula.selected_action}",
                f"dbt_meta:tier={enriched.sla.business_criticality},breach_cost=${enriched.sla.breach_cost_per_hour:.0f}/hr",
            ]
            if enriched.sla.inherited_from:
                rationale.append(f"inherited_from:{enriched.sla.inherited_from}")
            if policy_out.policy_override:
                rationale.append(f"policy_override:{policy_out.policy_override.policy_id}")

            decision = DecisionResult(
                decision_id=decision_id,
                event_id=enriched.event_id,
                decision_provider=eval_out.provider_name,
                action=gate.action,  # type: ignore[arg-type]
                sla_risk_score=eval_out.sla_risk_score,
                confidence=formula.confidence,
                latency_ms=eval_out.latency_ms,
                output_tokens=eval_out.output_tokens,
                autonomy_mode=autonomy_mode,  # type: ignore[arg-type]
                execution_status=gate.execution_status,  # type: ignore[arg-type]
                policy_version_sha=policy_out.policy_version_sha,
                cost_breakdown=[ActionCostBreakdown(**asdict(r)) for r in policy_out.breakdown],
                policy_override=(
                    PolicyOverrideOut(**asdict(policy_out.policy_override))
                    if policy_out.policy_override
                    else None
                ),
                directives=DirectivesOut(**asdict(gate.directives)),
                estimated_cost_delta_usd=policy_out.estimated_cost_delta_usd,
                rationale_factors=rationale,
                created_at=now,
            )
    except Exception as exc:
        # Fail-open guarantee (G1.4): never block or break a scheduled pipeline task
        decision = DecisionResult(
            decision_id=decision_id,
            event_id=enriched.event_id,
            decision_provider="fail-open",
            action="RUN_NOW",
            sla_risk_score=0.0,
            confidence=0.0,
            latency_ms=0.0,
            output_tokens=0,
            autonomy_mode=autonomy_mode,  # type: ignore[arg-type]
            execution_status="AUTO_APPLIED",
            policy_version_sha=policy_engine.version_sha,
            cost_breakdown=[],
            policy_override=None,
            directives=DirectivesOut(
                applied=False,
                execute_immediately=True,
                target_tier=enriched.compute.current_tier,
                defer_seconds=0,
            ),
            estimated_cost_delta_usd=0.0,
            rationale_factors=[f"fail_open:{type(exc).__name__}"],
            created_at=now,
        )

    record = EventDecisionResponse(event=enriched, decision=decision)
    state.decisions_by_key[idem_key] = record
    state.event_log.insert(0, record)
    return record, False


@router.post("/events", response_model=EventDecisionResponse, status_code=status.HTTP_201_CREATED)
async def ingest_event(
    event: PipelineEvent,
    request: Request,
    response: Response,
    x_pipeguard_key: str | None = Header(default=None),
) -> EventDecisionResponse:
    _verify_ingest_key(request, x_pipeguard_key)
    record, from_cache = await _process_event(request, event)
    if from_cache:
        response.status_code = status.HTTP_200_OK
    return record


@router.post("/webhooks/airflow")
async def airflow_webhook(
    event: PipelineEvent,
    request: Request,
    x_pipeguard_key: str | None = Header(default=None),
) -> dict[str, Any]:
    _verify_ingest_key(request, x_pipeguard_key)
    record, _ = await _process_event(request, event)
    return {
        "decision": record.decision.model_dump(mode="json"),
        "directives": record.decision.directives.model_dump(mode="json"),
    }


@router.get("/events")
async def list_events(request: Request, limit: int = 50) -> dict[str, Any]:
    items = [r.model_dump(mode="json") for r in request.app.state.event_log[:limit]]
    return {"items": items, "total": len(request.app.state.event_log)}


@router.get("/lineage/{model_name}")
async def get_lineage(model_name: str, request: Request) -> dict[str, Any]:
    resolver = request.app.state.lineage_resolver
    if resolver is None:
        return {"model": model_name, "nodes": [], "edges": []}
    return resolver.get_lineage(model_name)
