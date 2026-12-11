from __future__ import annotations

import hmac
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Header, HTTPException, Request, Response, status

from app.routers.control_plane import compute_metrics_summary
from app.schemas.events import (
    ActionCostBreakdown,
    DecisionResult,
    DirectivesOut,
    EventDecisionResponse,
    PipelineEvent,
    PolicyOverrideOut,
)
from app.services.cost_formula import CostFormulaInput, evaluate_cost_formula
from app.services.git_pr_service import PatchPRRequest, build_branch_name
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


async def _run_repair_pipeline(state: Any, event: PipelineEvent, decision: DecisionResult) -> None:
    if event.error_context is None or state.repair_registry is None or state.sandbox_verifier is None:
        return

    provider = state.repair_registry.active
    await state.ws_manager.broadcast(
        "patch.generating",
        {
            "decision_id": str(decision.decision_id),
            "event_id": str(event.event_id),
            "repair_provider": provider.provider_id,
            "file_path": event.error_context.file_path,
        },
    )

    graph_memory: dict[str, Any] = {
        "model": event.dbt_model or "",
        "operator_feedback": [],
        "verified_repairs": [],
        "downstream_dependents": [],
        "query_ms": 0.0,
    }
    if event.dbt_model and getattr(state, "relate_store", None) is not None:
        graph_memory = state.relate_store.get_repair_memory(event.dbt_model)

    repair_ctx = {
        "dag_id": event.dag_id,
        "task_id": event.task_id,
        "dbt_model": event.dbt_model,
        "event_type": event.event_type,
        "error_context": event.error_context.model_dump(mode="json"),
        "downstream_consumers": event.sla.downstream_consumers,
        "graph_memory": graph_memory,
        "locale": getattr(state, "locale", "en"),
    }
    raw_patch = await provider.generate_patch(repair_ctx)
    patch_id = str(uuid4())

    await state.ws_manager.broadcast(
        "patch.verifying",
        {
            "decision_id": str(decision.decision_id),
            "event_id": str(event.event_id),
            "command": f"dbt build --select {event.dbt_model}+" if event.dbt_model else "python -m py_compile",
        },
    )

    sandbox_out = await state.sandbox_verifier.verify(
        patch_id=patch_id,
        file_path=event.error_context.file_path,
        language=event.error_context.language,
        patched_code=raw_patch.patched_code,
        dbt_model=event.dbt_model,
        locale=getattr(state, "locale", "en"),
    )

    pr_branch: str | None = build_branch_name(event.dbt_model, event.error_context.file_path, patch_id)
    pr_url: str | None = None

    if not sandbox_out.safety_checks.eligible_for_pr:
        patch_status = "ESCALATED_TO_HUMAN"
        pr_branch = None
    elif state.autonomy_mode == "SHADOW":
        patch_status = "SIMULATED"
    elif state.autonomy_mode == "AUTOPILOT":
        # Autopilot opens verified PR automatically, NEVER auto-merges (G5.4)
        delivery = await state.git_pr_service.open_verified_pr(
            PatchPRRequest(
                patch_id=patch_id,
                dbt_model=event.dbt_model,
                file_path=event.error_context.file_path,
                patched_code=raw_patch.patched_code,
                unified_diff=raw_patch.unified_diff,
                root_cause=raw_patch.root_cause,
                summary=raw_patch.summary,
                sandbox_summary=sandbox_out.verification.stdout_summary,
                eligible_for_pr=True,
            )
        )
        pr_branch = delivery.pr_branch
        pr_url = delivery.pr_url
        patch_status = "PR_OPENED"
    else:
        patch_status = "PR_READY"

    patch_record = {
        "patch_id": patch_id,
        "decision_id": str(decision.decision_id),
        "event_id": str(event.event_id),
        "repair_provider": raw_patch.repair_provider,
        "file_path": event.error_context.file_path,
        "language": event.error_context.language,
        "root_cause": raw_patch.root_cause,
        "summary": raw_patch.summary,
        "unified_diff": raw_patch.unified_diff,
        "patched_code": raw_patch.patched_code,
        "safety_checks": asdict(sandbox_out.safety_checks),
        "sandbox_verification": asdict(sandbox_out.verification),
        "pr_branch": pr_branch,
        "pr_url": pr_url,
        "status": patch_status,
        "generation_latency_ms": raw_patch.generation_latency_ms,
        "graph_memory_used": {
            "query_ms": graph_memory.get("query_ms", 0.0),
            "operator_feedback": graph_memory.get("operator_feedback", []),
            "verified_repairs_count": len(graph_memory.get("verified_repairs", [])),
            "downstream_dependents": graph_memory.get("downstream_dependents", []),
        },
        "created_at": datetime.now(timezone.utc).isoformat(),
        "_dbt_model": event.dbt_model,
        "_input_tokens": raw_patch.input_tokens,
        "_output_tokens": raw_patch.output_tokens,
    }
    state.patches_by_id[patch_id] = patch_record
    await state.db_store.upsert_patch(patch_record)
    if getattr(state, "relate_store", None) is not None:
        state.relate_store.record_patch(patch_record, dbt_model=event.dbt_model)
    public_patch = {k: v for k, v in patch_record.items() if not k.startswith("_")}
    await state.ws_manager.broadcast("patch.generated", public_patch)
    await state.ws_manager.broadcast("metrics.updated", compute_metrics_summary(state))


async def _process_event(request: Request, event: PipelineEvent) -> tuple[EventDecisionResponse, bool]:
    state = request.app.state
    idem_key = event.resolved_idempotency_key()

    cached: EventDecisionResponse | None = state.decisions_by_key.get(idem_key)
    if cached is not None:
        return cached, True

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

    try:
        provider = state.decision_provider
        if enriched.hook_phase == "on_failure":
            fail_eval = await provider.evaluate_failure(enriched.model_dump(mode="json"))
            action = "REPAIR_CODE" if fail_eval.is_code_error else "ASK_HUMAN"
            sla_risk = 9.0 if enriched.sla.business_criticality == "critical" else 5.0
            gate = evaluate_policy_gate(
                decision_id=str(decision_id),
                autonomy_mode=autonomy_mode,
                proposed_action=action,
                current_tier=enriched.compute.current_tier,
                target_tier=enriched.compute.current_tier,
                defer_minutes=None,
                sla_risk_score=sla_risk,
                confidence=fail_eval.confidence,
                confidence_threshold=threshold,
            )
            decision = DecisionResult(
                decision_id=decision_id,
                event_id=enriched.event_id,
                decision_provider=fail_eval.provider_name,
                action=gate.action,  # type: ignore[arg-type]
                sla_risk_score=sla_risk,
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
            metadata_payload = enriched.model_dump(mode="json")
            blast_info: dict[str, Any] | None = None
            if enriched.dbt_model and getattr(state, "relate_store", None) is not None:
                blast_info = state.relate_store.get_blast_radius(enriched.dbt_model)
                metadata_payload["blast_radius"] = {
                    "downstream_count": blast_info["downstream_count"],
                    "total_blast_radius_usd_per_hr": blast_info["total_blast_radius_usd_per_hr"],
                    "recent_incidents": blast_info["recent_incidents"],
                    "recent_rejections": blast_info["recent_rejections"],
                }
            eval_out = await provider.evaluate_pre_flight(metadata_payload)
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
            if blast_info is not None:
                rationale.append(
                    f"relate_blast_radius:{blast_info['downstream_count']}_models_"
                    f"${blast_info['total_blast_radius_usd_per_hr']:.0f}/hr ({blast_info['query_ms']}ms)"
                )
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
    await state.db_store.save_event_decision(record)
    if getattr(state, "relate_store", None) is not None:
        state.relate_store.record_event_decision(record)

    await state.ws_manager.broadcast("decision.created", record.model_dump(mode="json"))
    await state.ws_manager.broadcast("metrics.updated", compute_metrics_summary(state))

    if decision.action == "REPAIR_CODE":
        await _run_repair_pipeline(state, enriched, decision)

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
