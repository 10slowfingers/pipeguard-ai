from __future__ import annotations

import csv
import hmac
import io
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any, Literal
from uuid import uuid4

from fastapi import APIRouter, Header, HTTPException, Request, Response, WebSocket, WebSocketDisconnect, status
from pydantic import BaseModel, Field

from app.services.git_pr_service import PatchPRRequest
from app.services.policy_compiler import merge_policy_to_yaml, preview_policy
from app.services.policy_gate import evaluate_policy_gate

router = APIRouter(tags=["control-plane"])


def _verify_admin(request: Request, authorization: str | None) -> None:
    expected: str = request.app.state.admin_token
    if not expected:
        return
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing Bearer admin token")
    token = authorization.removeprefix("Bearer ").strip()
    if not hmac.compare_digest(token, expected):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid admin token")


async def record_audit(
    state: Any,
    action_type: str,
    entity_type: str,
    entity_id: str,
    before_state: Any = None,
    after_state: Any = None,
    actor: str = "operator",
) -> dict[str, Any]:
    entry = {
        "id": str(uuid4()),
        "actor": actor,
        "action_type": action_type,
        "entity_type": entity_type,
        "entity_id": entity_id,
        "before_state": before_state,
        "after_state": after_state,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    state.audit_logs.insert(0, entry)
    await state.db_store.save_audit_log(entry)
    return entry


def compute_metrics_summary(state: Any) -> dict[str, Any]:
    saved_real = 0.0
    saved_sim = 0.0
    sla_prevented = 0
    latencies: list[float] = []
    pending_approvals = 0
    zero_tok_count = 0
    ai_cost = 0.0

    for rec in state.event_log:
        dec = rec.decision
        latencies.append(dec.latency_ms)
        if dec.output_tokens == 0:
            zero_tok_count += 1
        # Layer 1 input cost (~500 tokens @ $0.10 / 1M input tokens = $0.00005 per event)
        ai_cost += 0.00005
        if dec.execution_status == "PENDING_APPROVAL":
            pending_approvals += 1
        if dec.estimated_cost_delta_usd > 0:
            if dec.execution_status == "SIMULATED":
                saved_sim += dec.estimated_cost_delta_usd
            elif dec.execution_status in {"AUTO_APPLIED", "APPROVED"}:
                saved_real += dec.estimated_cost_delta_usd
        if dec.sla_risk_score >= 7.5 and dec.action in {"SCALE_UP", "REPAIR_CODE"}:
            sla_prevented += 1

    patches = list(state.patches_by_id.values())
    verified_prs = sum(1 for p in patches if p["status"] in {"PR_READY", "PR_OPENED"})
    escalated = sum(1 for p in patches if p["status"] == "ESCALATED_TO_HUMAN")
    for p in patches:
        # Approximate Layer 2 token cost when invoked
        ai_cost += (p.get("_input_tokens", 0) * 1.25 + p.get("_output_tokens", 0) * 4.25) / 1_000_000.0

    total = len(state.event_log)
    avg_latency = round(sum(latencies) / total, 2) if total else 0.0
    zero_ratio = round((zero_tok_count / total) * 100.0, 1) if total else 100.0

    return {
        "saved_compute_usd": round(saved_real, 2),
        "simulated_saved_usd": round(saved_sim, 2),
        "total_ai_cost_usd": round(ai_cost, 6),
        "zero_output_token_ratio_pct": zero_ratio,
        "sla_breaches_prevented": sla_prevented,
        "verified_prs_opened": verified_prs,
        "escalated_to_human_count": escalated,
        "avg_decision_latency_ms": avg_latency,
        "pending_approvals_count": pending_approvals,
    }


def _public_patch(patch: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in patch.items() if not k.startswith("_")}


class AutonomyUpdate(BaseModel):
    mode: Literal["SHADOW", "COPILOT", "AUTOPILOT"]
    confidence_threshold: float | None = Field(default=None, ge=0.5, le=0.99)


class CalibrationRequest(BaseModel):
    confidence_threshold: float = Field(ge=0.5, le=0.99)


class ProviderUpdate(BaseModel):
    repair_provider: str


class PolicyInput(BaseModel):
    natural_language_rule: str = Field(min_length=3)
    lookback_events: int = Field(default=50, ge=1, le=500)


class OpenPRInput(BaseModel):
    pr_title: str | None = None


class NoteInput(BaseModel):
    reason: str | None = None
    reviewer_note: str | None = None


class GraphAskInput(BaseModel):
    question: str = ""
    preset_id: str | None = None


class LocaleUpdate(BaseModel):
    locale: Literal["en", "tr"]


@router.get("/api/v1/locale")
async def get_locale(request: Request, authorization: str | None = Header(default=None)) -> dict[str, Any]:
    _verify_admin(request, authorization)
    return {"locale": getattr(request.app.state, "locale", "en")}


@router.put("/api/v1/locale")
async def update_locale(
    body: LocaleUpdate,
    request: Request,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    _verify_admin(request, authorization)
    state = request.app.state
    state.locale = body.locale
    await state.db_store.save_system_state("locale", {"locale": body.locale})
    payload = {"locale": body.locale}
    await state.ws_manager.broadcast("locale.changed", payload)
    return payload


@router.get("/api/v1/autonomy")
async def get_autonomy(request: Request, authorization: str | None = Header(default=None)) -> dict[str, Any]:
    _verify_admin(request, authorization)
    return {
        "mode": request.app.state.autonomy_mode,
        "confidence_threshold": request.app.state.confidence_threshold,
        "updated_at": request.app.state.autonomy_updated_at,
    }


@router.put("/api/v1/autonomy")
async def update_autonomy(
    body: AutonomyUpdate,
    request: Request,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    _verify_admin(request, authorization)
    state = request.app.state
    before = {"mode": state.autonomy_mode, "confidence_threshold": state.confidence_threshold}
    previous_mode = state.autonomy_mode
    state.autonomy_mode = body.mode
    if body.confidence_threshold is not None:
        state.confidence_threshold = body.confidence_threshold
    state.autonomy_updated_at = datetime.now(timezone.utc).isoformat()
    after = {"mode": state.autonomy_mode, "confidence_threshold": state.confidence_threshold}
    await state.db_store.save_system_state("autonomy_mode", after)
    await record_audit(state, "AUTONOMY_CHANGED", "system_state", "autonomy_mode", before, after)

    payload = {
        "mode": state.autonomy_mode,
        "previous_mode": previous_mode,
        "confidence_threshold": state.confidence_threshold,
        "updated_at": state.autonomy_updated_at,
    }
    await state.ws_manager.broadcast("autonomy.changed", payload)
    return payload


@router.post("/api/v1/calibration/simulate")
async def simulate_calibration(
    body: CalibrationRequest,
    request: Request,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    _verify_admin(request, authorization)
    state = request.app.state
    mode = state.autonomy_mode if state.autonomy_mode != "SHADOW" else "COPILOT"
    cur_threshold = state.confidence_threshold

    auto_new = 0
    pending_new = 0
    pending_cur = 0
    saved_new = 0.0
    saved_cur = 0.0

    for rec in state.event_log:
        dec = rec.decision
        ev = rec.event
        new_gate = evaluate_policy_gate(
            decision_id=str(dec.decision_id),
            autonomy_mode=mode,
            proposed_action=dec.action,
            current_tier=ev.compute.current_tier,
            target_tier=dec.directives.target_tier,
            defer_minutes=60 if dec.action == "DEFER" else None,
            sla_risk_score=dec.sla_risk_score,
            confidence=dec.confidence,
            confidence_threshold=body.confidence_threshold,
        )
        cur_gate = evaluate_policy_gate(
            decision_id=str(dec.decision_id),
            autonomy_mode=mode,
            proposed_action=dec.action,
            current_tier=ev.compute.current_tier,
            target_tier=dec.directives.target_tier,
            defer_minutes=60 if dec.action == "DEFER" else None,
            sla_risk_score=dec.sla_risk_score,
            confidence=dec.confidence,
            confidence_threshold=cur_threshold,
        )
        if new_gate.execution_status == "AUTO_APPLIED":
            auto_new += 1
            if dec.estimated_cost_delta_usd > 0:
                saved_new += dec.estimated_cost_delta_usd
        else:
            pending_new += 1

        if cur_gate.execution_status == "AUTO_APPLIED" and dec.estimated_cost_delta_usd > 0:
            saved_cur += dec.estimated_cost_delta_usd
        elif cur_gate.execution_status != "AUTO_APPLIED":
            pending_cur += 1

    return {
        "threshold": body.confidence_threshold,
        "current_threshold": cur_threshold,
        "evaluated_decisions": len(state.event_log),
        "auto_applied_count": auto_new,
        "pending_approval_count": pending_new,
        "delta_auto_saved_usd": round(saved_new - saved_cur, 2),
        "delta_manual_reviews": pending_new - pending_cur,
    }


@router.get("/api/v1/providers")
async def get_providers(request: Request, authorization: str | None = Header(default=None)) -> dict[str, Any]:
    _verify_admin(request, authorization)
    state = request.app.state
    registry = state.repair_registry
    return {
        "decision_provider": getattr(state.decision_provider, "provider_name", "gemini-decision-1"),
        "repair_provider": registry.active.provider_id if registry else None,
        "local_only_code": registry.active.local_only_code if registry else False,
        "available_repair_providers": registry.list_metadata() if registry else [],
    }


@router.put("/api/v1/providers")
async def update_providers(
    body: ProviderUpdate,
    request: Request,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    _verify_admin(request, authorization)
    state = request.app.state
    registry = state.repair_registry
    if registry is None:
        raise HTTPException(status_code=503, detail="RepairProviderRegistry not configured")
    before = {"repair_provider": registry.active.provider_id}
    try:
        active = registry.switch(body.repair_provider)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    after = {"repair_provider": active.provider_id, "local_only_code": active.local_only_code}
    await state.db_store.save_system_state(
        "providers",
        {
            "decision_provider": getattr(state.decision_provider, "provider_name", "gemini-decision-1"),
            "repair_provider": active.provider_id,
        },
    )
    await record_audit(state, "PROVIDER_CHANGED", "system_state", "providers", before, after)

    await state.ws_manager.broadcast("provider.changed", after)
    return {
        "decision_provider": getattr(state.decision_provider, "provider_name", "gemini-decision-1"),
        "repair_provider": active.provider_id,
        "local_only_code": active.local_only_code,
        "available_repair_providers": registry.list_metadata(),
    }


@router.post("/api/v1/decisions/{decision_id}/approve")
async def approve_decision(
    decision_id: str,
    request: Request,
    body: NoteInput | None = None,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    _verify_admin(request, authorization)
    state = request.app.state
    for rec in state.event_log:
        if str(rec.decision.decision_id) == decision_id:
            before = {"execution_status": rec.decision.execution_status}
            rec.decision.execution_status = "APPROVED"
            rec.decision.directives.applied = True
            await state.db_store.update_decision_status(rec.decision)
            if getattr(state, "relate_store", None) is not None:
                state.relate_store.record_feedback(
                    target_type="decision",
                    target_id=decision_id,
                    verdict="APPROVED",
                    reason=(body.reviewer_note or body.reason or "") if body else "",
                )
            await record_audit(state, "DECISION_APPROVED", "decision", decision_id, before, {"execution_status": "APPROVED"})
            dec_dict = rec.decision.model_dump(mode="json")
            await state.ws_manager.broadcast("decision.updated", dec_dict)
            await state.ws_manager.broadcast("metrics.updated", compute_metrics_summary(state))
            return dec_dict
    raise HTTPException(status_code=404, detail="Decision not found")


@router.post("/api/v1/decisions/{decision_id}/reject")
async def reject_decision(
    decision_id: str,
    request: Request,
    body: NoteInput | None = None,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    _verify_admin(request, authorization)
    state = request.app.state
    for rec in state.event_log:
        if str(rec.decision.decision_id) == decision_id:
            before = {"execution_status": rec.decision.execution_status}
            rec.decision.execution_status = "REJECTED"
            rec.decision.directives.applied = False
            rec.decision.directives.execute_immediately = True
            rec.decision.directives.target_tier = rec.event.compute.current_tier
            rec.decision.directives.defer_seconds = 0
            await state.db_store.update_decision_status(rec.decision)
            if getattr(state, "relate_store", None) is not None:
                state.relate_store.record_feedback(
                    target_type="decision",
                    target_id=decision_id,
                    verdict="REJECTED",
                    reason=(body.reason or body.reviewer_note or "") if body else "",
                )
            await record_audit(state, "DECISION_REJECTED", "decision", decision_id, before, {"execution_status": "REJECTED"})
            dec_dict = rec.decision.model_dump(mode="json")
            await state.ws_manager.broadcast("decision.updated", dec_dict)
            await state.ws_manager.broadcast("metrics.updated", compute_metrics_summary(state))
            return dec_dict
    raise HTTPException(status_code=404, detail="Decision not found")


@router.get("/api/v1/patches")
async def list_patches(
    request: Request,
    status_filter: str | None = None,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    _verify_admin(request, authorization)
    patches = [_public_patch(p) for p in request.app.state.patches_by_id.values()]
    if status_filter:
        patches = [p for p in patches if p["status"] == status_filter]
    return {"items": patches}


@router.get("/api/v1/patches/{patch_id}")
async def get_patch(
    patch_id: str,
    request: Request,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    _verify_admin(request, authorization)
    patch = request.app.state.patches_by_id.get(patch_id)
    if not patch:
        raise HTTPException(status_code=404, detail="Patch not found")
    return _public_patch(patch)


@router.get("/api/v1/patches/{patch_id}/download")
async def download_patch(
    patch_id: str,
    request: Request,
    authorization: str | None = Header(default=None),
) -> Response:
    _verify_admin(request, authorization)
    patch = request.app.state.patches_by_id.get(patch_id)
    if not patch:
        raise HTTPException(status_code=404, detail="Patch not found")
    return Response(
        content=patch["unified_diff"],
        media_type="text/x-diff",
        headers={"Content-Disposition": f'attachment; filename="pipeguard-{patch_id[:8]}.patch"'},
    )


@router.post("/api/v1/patches/{patch_id}/open-pr")
async def open_patch_pr(
    patch_id: str,
    body: OpenPRInput,
    request: Request,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    _verify_admin(request, authorization)
    state = request.app.state
    patch = state.patches_by_id.get(patch_id)
    if not patch:
        raise HTTPException(status_code=404, detail="Patch not found")
    if not patch["safety_checks"]["eligible_for_pr"]:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Patch failed dbt sandbox verification; PR creation is blocked (ESCALATED_TO_HUMAN)",
        )
    delivery = await state.git_pr_service.open_verified_pr(
        PatchPRRequest(
            patch_id=patch_id,
            dbt_model=patch.get("_dbt_model"),
            file_path=patch["file_path"],
            patched_code=patch["patched_code"],
            unified_diff=patch["unified_diff"],
            root_cause=patch["root_cause"],
            summary=patch["summary"],
            sandbox_summary=patch["sandbox_verification"]["stdout_summary"],
            eligible_for_pr=True,
            pr_title=body.pr_title,
        )
    )
    before = {"status": patch["status"], "pr_url": patch["pr_url"]}
    patch["pr_branch"] = delivery.pr_branch
    patch["pr_url"] = delivery.pr_url
    patch["status"] = "PR_OPENED"
    await state.db_store.upsert_patch(patch)
    if getattr(state, "relate_store", None) is not None:
        state.relate_store.record_feedback(
            target_type="patch",
            target_id=patch_id,
            verdict="APPROVED",
            reason=body.pr_title or "Doğrulanmış PR açıldı",
        )
    await record_audit(state, "PATCH_PR_OPENED", "code_patch", patch_id, before, {"status": "PR_OPENED", "pr_branch": delivery.pr_branch})

    public = _public_patch(patch)
    await state.ws_manager.broadcast("patch.updated", public)
    await state.ws_manager.broadcast("metrics.updated", compute_metrics_summary(state))
    return public


@router.post("/api/v1/patches/{patch_id}/reject")
async def reject_patch(
    patch_id: str,
    request: Request,
    body: NoteInput | None = None,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    _verify_admin(request, authorization)
    state = request.app.state
    patch = state.patches_by_id.get(patch_id)
    if not patch:
        raise HTTPException(status_code=404, detail="Patch not found")
    before = {"status": patch["status"]}
    patch["status"] = "REJECTED"
    await state.db_store.upsert_patch(patch)
    reject_reason = (body.reason or body.reviewer_note or "") if body else ""
    if getattr(state, "relate_store", None) is not None:
        state.relate_store.record_feedback(
            target_type="patch",
            target_id=patch_id,
            verdict="REJECTED",
            reason=reject_reason,
        )
    await record_audit(
        state,
        "PATCH_REJECTED",
        "code_patch",
        patch_id,
        before,
        {"status": "REJECTED", "reason": reject_reason},
    )
    public = _public_patch(patch)
    await state.ws_manager.broadcast("patch.updated", public)
    return public


@router.get("/api/v1/policies")
async def list_policies(request: Request, authorization: str | None = Header(default=None)) -> dict[str, Any]:
    _verify_admin(request, authorization)
    return {
        "policy_version_sha": request.app.state.policy_engine.version_sha,
        "items": list(request.app.state.policy_proposals.values()),
    }


@router.post("/api/v1/policies/preview")
async def preview_policy_endpoint(
    body: PolicyInput,
    request: Request,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    _verify_admin(request, authorization)
    state = request.app.state
    if state.repair_registry is None:
        raise HTTPException(status_code=503, detail="RepairProvider not configured")
    try:
        res = await preview_policy(
            natural_language_rule=body.natural_language_rule,
            repair_provider=state.repair_registry.active,
            yaml_path=state.policy_yaml_path,
            historical_records=state.event_log[: body.lookback_events],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "compiled_rule": res.compiled_rule,
        "yaml_content": res.yaml_content,
        "yaml_diff": res.yaml_diff,
        "impact_preview": asdict(res.impact),
    }


@router.post("/api/v1/policies", status_code=status.HTTP_201_CREATED)
async def create_policy_proposal(
    body: PolicyInput,
    request: Request,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    _verify_admin(request, authorization)
    state = request.app.state
    if state.repair_registry is None:
        raise HTTPException(status_code=503, detail="RepairProvider not configured")
    try:
        res = await preview_policy(
            natural_language_rule=body.natural_language_rule,
            repair_provider=state.repair_registry.active,
            yaml_path=state.policy_yaml_path,
            historical_records=state.event_log[: body.lookback_events],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    policy_id = str(uuid4())
    proposal = {
        "policy_id": policy_id,
        "natural_language_rule": body.natural_language_rule,
        "yaml_content": res.yaml_content,
        "yaml_diff": res.yaml_diff,
        "compiled_rule": res.compiled_rule,
        "git_status": "PENDING_MERGE",
        "is_active": False,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    state.policy_proposals[policy_id] = proposal
    await state.db_store.upsert_policy(proposal)
    await state.ws_manager.broadcast("policy.proposed", proposal)
    return proposal


@router.post("/api/v1/policies/{policy_id}/merge")
async def merge_policy_proposal(
    policy_id: str,
    request: Request,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    _verify_admin(request, authorization)
    state = request.app.state
    proposal = state.policy_proposals.get(policy_id)
    if not proposal:
        raise HTTPException(status_code=404, detail="Policy proposal not found")
    before = {"git_status": proposal["git_status"], "policy_version_sha": state.policy_engine.version_sha}
    try:
        state.policy_engine = merge_policy_to_yaml(proposal["compiled_rule"], state.policy_yaml_path)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    proposal["git_status"] = "MERGED"
    proposal["is_active"] = True
    await state.db_store.upsert_policy(proposal)
    if getattr(state, "relate_store", None) is not None:
        state.relate_store.sync_policies(state.policy_engine._policies)
    await record_audit(
        state,
        "POLICY_MERGED",
        "sla_policy",
        policy_id,
        before,
        {"git_status": "MERGED", "policy_version_sha": state.policy_engine.version_sha},
    )
    await state.ws_manager.broadcast("policy.merged", proposal)
    return proposal


@router.get("/api/v1/metrics/summary")
async def get_metrics_summary(request: Request, authorization: str | None = Header(default=None)) -> dict[str, Any]:
    _verify_admin(request, authorization)
    return compute_metrics_summary(request.app.state)


@router.get("/api/v1/shadow-report")
async def get_shadow_report(request: Request, authorization: str | None = Header(default=None)) -> dict[str, Any]:
    _verify_admin(request, authorization)
    state = request.app.state
    summary = compute_metrics_summary(state)
    total = len(state.event_log)
    deferred = sum(1 for r in state.event_log if r.decision.action == "DEFER")
    downgraded = sum(1 for r in state.event_log if r.decision.action == "DOWNGRADE")
    escalations = sum(1 for r in state.event_log if r.decision.action == "ASK_HUMAN") + summary["escalated_to_human_count"]
    return {
        "window_days": 14,
        "total_decisions_evaluated": total,
        "projected_savings_usd": round(summary["saved_compute_usd"] + summary["simulated_saved_usd"], 2),
        "would_defer_count": deferred,
        "would_downgrade_count": downgraded,
        "verified_prs_count": summary["verified_prs_opened"],
        "human_escalation_rate_pct": round((escalations / total) * 100.0, 1) if total else 0.0,
    }


@router.get("/api/v1/metrics/export")
async def export_metrics(
    request: Request,
    format: Literal["csv", "json"] = "csv",
    authorization: str | None = Header(default=None),
) -> Response:
    _verify_admin(request, authorization)
    rows = [
        {
            "decision_id": str(r.decision.decision_id),
            "timestamp": r.decision.created_at.isoformat(),
            "dag_id": r.event.dag_id,
            "dbt_model": r.event.dbt_model or "",
            "action": r.decision.action,
            "execution_status": r.decision.execution_status,
            "confidence": r.decision.confidence,
            "estimated_cost_delta_usd": r.decision.estimated_cost_delta_usd,
            "policy_version_sha": r.decision.policy_version_sha,
        }
        for r in request.app.state.event_log
    ]
    if format == "json":
        import json

        return Response(content=json.dumps({"items": rows}, indent=2), media_type="application/json")

    buf = io.StringIO()
    fieldnames = [
        "decision_id", "timestamp", "dag_id", "dbt_model", "action",
        "execution_status", "confidence", "estimated_cost_delta_usd", "policy_version_sha",
    ]
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="pipeguard-finops-report.csv"'},
    )


@router.get("/api/v1/audit-logs")
async def list_audit_logs(
    request: Request,
    limit: int = 100,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    _verify_admin(request, authorization)
    return {"items": request.app.state.audit_logs[:limit]}


@router.get("/api/v1/integrations")
async def list_integrations(request: Request, authorization: str | None = Header(default=None)) -> dict[str, Any]:
    _verify_admin(request, authorization)
    state = request.app.state
    last_event_at = state.event_log[0].decision.created_at.isoformat() if state.event_log else None
    return {
        "items": [
            {"provider": "airflow", "name": "Airflow Pre-Flight & Failure Hook", "status": "CONNECTED" if last_event_at else "AWAITING_EVENTS", "last_event_at": last_event_at},
            {"provider": "dbt", "name": "dbt manifest.json & DuckDB Sandbox", "status": "CONNECTED" if state.lineage_resolver else "DISCONNECTED", "last_event_at": last_event_at},
            {"provider": "relate", "name": "Neo4j Relate Embedded Graph (In-Process Cypher)", "status": "CONNECTED" if getattr(state, "relate_store", None) and state.relate_store.connected else "DISCONNECTED", "last_event_at": last_event_at},
            {"provider": "github", "name": "GitHub Verified PR Delivery", "status": "CONNECTED" if state.git_pr_service._token else "LOCAL_PATCH_MODE", "last_event_at": None},
        ]
    }


@router.get("/api/v1/graph/overview")
async def get_graph_overview(
    request: Request,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    _verify_admin(request, authorization)
    store = getattr(request.app.state, "relate_store", None)
    if store is None:
        raise HTTPException(status_code=503, detail="Relate graph store not initialized")
    return store.get_overview()


@router.get("/api/v1/graph/context/{model_name}")
async def get_graph_model_context(
    model_name: str,
    request: Request,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    _verify_admin(request, authorization)
    store = getattr(request.app.state, "relate_store", None)
    if store is None:
        raise HTTPException(status_code=503, detail="Relate graph store not initialized")
    return store.get_model_context(model_name)


@router.post("/api/v1/graph/ask")
async def ask_graph(
    body: GraphAskInput,
    request: Request,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    _verify_admin(request, authorization)
    store = getattr(request.app.state, "relate_store", None)
    if store is None:
        raise HTTPException(status_code=503, detail="Relate graph store not initialized")
    return store.ask(question=body.question, preset_id=body.preset_id)


@router.websocket("/ws/stream")
async def websocket_stream(ws: WebSocket) -> None:
    expected: str = ws.app.state.admin_token
    if expected:
        auth = ws.headers.get("authorization", "")
        token = auth.removeprefix("Bearer ").strip() if auth.startswith("Bearer ") else ws.query_params.get("token", "")
        if not token or not hmac.compare_digest(token, expected):
            await ws.close(code=4401)
            return
    manager = ws.app.state.ws_manager
    await manager.connect(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(ws)
