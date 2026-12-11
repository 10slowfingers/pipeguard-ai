from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.schemas.events import (
    ActionCostBreakdown,
    DecisionResult,
    DirectivesOut,
    EventDecisionResponse,
    PipelineEvent,
    PolicyOverrideOut,
)

logger = logging.getLogger(__name__)


def _as_dt(value: datetime | str | None) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, str) and value:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    return datetime.now(timezone.utc)


def _as_json(value: Any) -> str:
    return json.dumps(value, default=str)


def _ensure_dict(value: Any) -> Any:
    if isinstance(value, str):
        return json.loads(value)
    return value


class PostgresStore:
    """Async SQLAlchemy 2.0 + asyncpg persistence store matching db/init.sql.

    Fail-open by design: if PostgreSQL is unreachable, methods degrade cleanly
    to no-ops so pre_execute never blocks or fails.
    """

    def __init__(self, database_url: str, connect_timeout_sec: float = 1.5) -> None:
        self._database_url = database_url.strip()
        self._connect_timeout_sec = connect_timeout_sec
        self._engine: AsyncEngine | None = None
        self.connected: bool = False

    async def connect(self) -> bool:
        if not self._database_url:
            self.connected = False
            return False
        try:
            self._engine = create_async_engine(
                self._database_url,
                pool_pre_ping=True,
                connect_args={"timeout": self._connect_timeout_sec},
            )
            async with self._engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
            self.connected = True
            return True
        except Exception as exc:
            logger.warning("PostgreSQL unavailable (%s); continuing in-memory", exc)
            await self.close()
            return False

    async def close(self) -> None:
        self.connected = False
        if self._engine is not None:
            try:
                await self._engine.dispose()
            except Exception:
                pass
            self._engine = None

    async def hydrate_state(self, state: Any) -> None:
        if not self.connected or self._engine is None:
            return
        try:
            async with self._engine.connect() as conn:
                # 1. system_state (autonomy_mode, providers)
                sys_rows = (await conn.execute(text("SELECT key, value FROM system_state"))).mappings().all()
                for row in sys_rows:
                    val = _ensure_dict(row["value"]) or {}
                    if row["key"] == "autonomy_mode":
                        if isinstance(val.get("mode"), str):
                            state.autonomy_mode = val["mode"]
                        if isinstance(val.get("confidence_threshold"), (int, float)):
                            state.confidence_threshold = float(val["confidence_threshold"])
                    elif row["key"] == "providers" and state.repair_registry is not None:
                        rep = val.get("repair_provider")
                        if isinstance(rep, str):
                            try:
                                state.repair_registry.switch(rep)
                            except ValueError:
                                pass
                    elif row["key"] == "locale" and val.get("locale") in {"en", "tr"}:
                        state.locale = val["locale"]

                # 2. events + decisions + cost_metrics
                ev_rows = (
                    await conn.execute(
                        text(
                            """
                            SELECT
                                e.payload_json,
                                d.id AS decision_id,
                                d.event_id,
                                d.decision_provider,
                                d.action,
                                d.sla_risk_score,
                                d.confidence,
                                d.latency_ms,
                                d.output_tokens,
                                d.autonomy_mode,
                                d.execution_status,
                                d.policy_version_sha,
                                d.cost_breakdown,
                                d.policy_override,
                                d.directives,
                                d.rationale_factors,
                                d.created_at,
                                COALESCE(cm.saved_usd, 0) AS saved_usd
                            FROM decisions d
                            JOIN events e ON e.id = d.event_id
                            LEFT JOIN cost_metrics cm ON cm.decision_id = d.id
                            ORDER BY d.created_at DESC
                            LIMIT 500
                            """
                        )
                    )
                ).mappings().all()

                records: list[EventDecisionResponse] = []
                by_key: dict[str, EventDecisionResponse] = {}
                for row in ev_rows:
                    event = PipelineEvent.model_validate(_ensure_dict(row["payload_json"]))
                    breakdown_raw = _ensure_dict(row["cost_breakdown"]) or []
                    override_raw = _ensure_dict(row["policy_override"])
                    directives_raw = _ensure_dict(row["directives"]) or {}
                    rationale_raw = _ensure_dict(row["rationale_factors"]) or []
                    decision = DecisionResult(
                        decision_id=UUID(str(row["decision_id"])),
                        event_id=UUID(str(row["event_id"])),
                        decision_provider=str(row["decision_provider"]),
                        action=row["action"],
                        sla_risk_score=float(row["sla_risk_score"]),
                        confidence=float(row["confidence"]),
                        latency_ms=float(row["latency_ms"]),
                        output_tokens=int(row["output_tokens"]),
                        autonomy_mode=row["autonomy_mode"],
                        execution_status=row["execution_status"],
                        policy_version_sha=str(row["policy_version_sha"]),
                        cost_breakdown=[ActionCostBreakdown(**item) for item in breakdown_raw],
                        policy_override=PolicyOverrideOut(**override_raw) if override_raw else None,
                        directives=DirectivesOut(**directives_raw),
                        estimated_cost_delta_usd=float(row["saved_usd"]),
                        rationale_factors=list(rationale_raw),
                        created_at=_as_dt(row["created_at"]),
                    )
                    rec = EventDecisionResponse(event=event, decision=decision)
                    records.append(rec)
                    by_key[event.resolved_idempotency_key()] = rec

                state.event_log = records
                state.decisions_by_key = by_key

                # 3. code_patches
                patch_rows = (
                    await conn.execute(
                        text(
                            """
                            SELECT id, decision_id, event_id, repair_provider, file_path, language,
                                   root_cause, summary, unified_diff, patched_code, safety_checks,
                                   sandbox_verification, pr_branch, pr_url, status,
                                   generation_latency_ms, created_at
                            FROM code_patches
                            ORDER BY created_at DESC
                            LIMIT 200
                            """
                        )
                    )
                ).mappings().all()
                state.patches_by_id = {
                    str(r["id"]): {
                        "patch_id": str(r["id"]),
                        "decision_id": str(r["decision_id"]),
                        "event_id": str(r["event_id"]),
                        "repair_provider": r["repair_provider"],
                        "file_path": r["file_path"],
                        "language": r["language"],
                        "root_cause": r["root_cause"],
                        "summary": r["summary"],
                        "unified_diff": r["unified_diff"],
                        "patched_code": r["patched_code"],
                        "safety_checks": _ensure_dict(r["safety_checks"]),
                        "sandbox_verification": _ensure_dict(r["sandbox_verification"]),
                        "pr_branch": r["pr_branch"],
                        "pr_url": r["pr_url"],
                        "status": r["status"],
                        "generation_latency_ms": float(r["generation_latency_ms"]),
                        "created_at": _as_dt(r["created_at"]).isoformat(),
                    }
                    for r in patch_rows
                }

                # 4. sla_policies
                pol_rows = (
                    await conn.execute(
                        text(
                            """
                            SELECT id, natural_language_rule, yaml_content, yaml_diff,
                                   compiled_rule, git_status, is_active, created_at
                            FROM sla_policies
                            ORDER BY created_at DESC
                            LIMIT 100
                            """
                        )
                    )
                ).mappings().all()
                state.policy_proposals = {
                    str(r["id"]): {
                        "policy_id": str(r["id"]),
                        "natural_language_rule": r["natural_language_rule"],
                        "yaml_content": r["yaml_content"],
                        "yaml_diff": r["yaml_diff"] or "",
                        "compiled_rule": _ensure_dict(r["compiled_rule"]),
                        "git_status": r["git_status"],
                        "is_active": bool(r["is_active"]),
                        "created_at": _as_dt(r["created_at"]).isoformat(),
                    }
                    for r in pol_rows
                }

                # 5. audit_logs
                audit_rows = (
                    await conn.execute(
                        text(
                            """
                            SELECT id, actor, action_type, entity_type, entity_id,
                                   before_state, after_state, created_at
                            FROM audit_logs
                            ORDER BY created_at DESC
                            LIMIT 200
                            """
                        )
                    )
                ).mappings().all()
                state.audit_logs = [
                    {
                        "id": str(r["id"]),
                        "actor": r["actor"],
                        "action_type": r["action_type"],
                        "entity_type": r["entity_type"],
                        "entity_id": r["entity_id"],
                        "before_state": _ensure_dict(r["before_state"]),
                        "after_state": _ensure_dict(r["after_state"]),
                        "created_at": _as_dt(r["created_at"]).isoformat(),
                    }
                    for r in audit_rows
                ]
        except Exception as exc:
            logger.warning("Failed hydrating state from PostgreSQL: %s", exc)

    async def save_event_decision(self, record: EventDecisionResponse) -> None:
        if not self.connected or self._engine is None:
            return
        ev = record.event
        dec = record.decision
        baseline = float(ev.compute.estimated_run_cost_usd)
        saved = float(dec.estimated_cost_delta_usd)
        optimized = max(0.0, baseline - saved)
        try:
            async with self._engine.begin() as conn:
                await conn.execute(
                    text(
                        """
                        INSERT INTO events (
                            id, idempotency_key, occurred_at, hook_phase, orchestrator,
                            dag_id, task_id, dbt_model, run_id, try_number, event_type,
                            environment, source_mode, domain, inherited_from, current_tier,
                            estimated_run_cost_usd, payload_json
                        ) VALUES (
                            CAST(:id AS uuid), :idempotency_key, :occurred_at, :hook_phase, :orchestrator,
                            :dag_id, :task_id, :dbt_model, :run_id, :try_number, :event_type,
                            :environment, :source_mode, :domain, :inherited_from, :current_tier,
                            :estimated_run_cost_usd, CAST(:payload_json AS jsonb)
                        )
                        ON CONFLICT (idempotency_key) DO NOTHING
                        """
                    ),
                    {
                        "id": str(ev.event_id),
                        "idempotency_key": ev.resolved_idempotency_key(),
                        "occurred_at": _as_dt(ev.timestamp),
                        "hook_phase": ev.hook_phase,
                        "orchestrator": ev.orchestrator,
                        "dag_id": ev.dag_id,
                        "task_id": ev.task_id,
                        "dbt_model": ev.dbt_model,
                        "run_id": ev.run_id,
                        "try_number": ev.try_number,
                        "event_type": ev.event_type,
                        "environment": ev.environment,
                        "source_mode": ev.source_mode,
                        "domain": ev.domain,
                        "inherited_from": ev.sla.inherited_from,
                        "current_tier": ev.compute.current_tier,
                        "estimated_run_cost_usd": baseline,
                        "payload_json": _as_json(ev.model_dump(mode="json")),
                    },
                )
                await conn.execute(
                    text(
                        """
                        INSERT INTO decisions (
                            id, event_id, decision_provider, action, sla_risk_score,
                            confidence, latency_ms, output_tokens, autonomy_mode,
                            execution_status, policy_version_sha, cost_breakdown,
                            policy_override, directives, rationale_factors, created_at
                        ) VALUES (
                            CAST(:id AS uuid), CAST(:event_id AS uuid), :decision_provider, :action, :sla_risk_score,
                            :confidence, :latency_ms, :output_tokens, :autonomy_mode,
                            :execution_status, :policy_version_sha, CAST(:cost_breakdown AS jsonb),
                            CAST(:policy_override AS jsonb), CAST(:directives AS jsonb),
                            CAST(:rationale_factors AS jsonb), :created_at
                        )
                        ON CONFLICT (event_id) DO NOTHING
                        """
                    ),
                    {
                        "id": str(dec.decision_id),
                        "event_id": str(dec.event_id),
                        "decision_provider": dec.decision_provider,
                        "action": dec.action,
                        "sla_risk_score": float(dec.sla_risk_score),
                        "confidence": float(dec.confidence),
                        "latency_ms": float(dec.latency_ms),
                        "output_tokens": int(dec.output_tokens),
                        "autonomy_mode": dec.autonomy_mode,
                        "execution_status": dec.execution_status,
                        "policy_version_sha": dec.policy_version_sha,
                        "cost_breakdown": _as_json([r.model_dump(mode="json") for r in dec.cost_breakdown]),
                        "policy_override": _as_json(dec.policy_override.model_dump(mode="json")) if dec.policy_override else None,
                        "directives": _as_json(dec.directives.model_dump(mode="json")),
                        "rationale_factors": _as_json(dec.rationale_factors),
                        "created_at": _as_dt(dec.created_at),
                    },
                )
                await conn.execute(
                    text(
                        """
                        INSERT INTO cost_metrics (
                            decision_id, action, autonomy_mode, is_simulated,
                            baseline_cost_usd, optimized_cost_usd, saved_usd,
                            ai_inference_cost_usd, input_tokens, output_tokens,
                            sla_breach_prevented, verified_pr_created, recorded_at
                        ) VALUES (
                            CAST(:decision_id AS uuid), :action, :autonomy_mode, :is_simulated,
                            :baseline_cost_usd, :optimized_cost_usd, :saved_usd,
                            :ai_inference_cost_usd, :input_tokens, :output_tokens,
                            :sla_breach_prevented, :verified_pr_created, :recorded_at
                        )
                        ON CONFLICT (decision_id) DO NOTHING
                        """
                    ),
                    {
                        "decision_id": str(dec.decision_id),
                        "action": dec.action,
                        "autonomy_mode": dec.autonomy_mode,
                        "is_simulated": dec.execution_status == "SIMULATED",
                        "baseline_cost_usd": baseline,
                        "optimized_cost_usd": optimized,
                        "saved_usd": saved,
                        "ai_inference_cost_usd": 0.00005,
                        "input_tokens": 500,
                        "output_tokens": int(dec.output_tokens),
                        "sla_breach_prevented": bool(dec.sla_risk_score >= 7.5 and dec.action in {"SCALE_UP", "REPAIR_CODE"}),
                        "verified_pr_created": False,
                        "recorded_at": _as_dt(dec.created_at),
                    },
                )
        except Exception as exc:
            logger.warning("Failed saving event/decision to PostgreSQL: %s", exc)

    async def update_decision_status(self, decision: DecisionResult) -> None:
        if not self.connected or self._engine is None:
            return
        try:
            async with self._engine.begin() as conn:
                await conn.execute(
                    text(
                        """
                        UPDATE decisions
                        SET execution_status = :status,
                            directives = CAST(:directives AS jsonb),
                            resolved_at = NOW()
                        WHERE id = CAST(:id AS uuid)
                        """
                    ),
                    {
                        "id": str(decision.decision_id),
                        "status": decision.execution_status,
                        "directives": _as_json(decision.directives.model_dump(mode="json")),
                    },
                )
        except Exception as exc:
            logger.warning("Failed updating decision status in PostgreSQL: %s", exc)

    async def upsert_patch(self, patch: dict[str, Any]) -> None:
        if not self.connected or self._engine is None:
            return
        try:
            async with self._engine.begin() as conn:
                await conn.execute(
                    text(
                        """
                        INSERT INTO code_patches (
                            id, decision_id, event_id, repair_provider, file_path, language,
                            root_cause, summary, unified_diff, patched_code, safety_checks,
                            sandbox_verification, pr_branch, pr_url, status,
                            generation_latency_ms, created_at
                        ) VALUES (
                            CAST(:id AS uuid), CAST(:decision_id AS uuid), CAST(:event_id AS uuid),
                            :repair_provider, :file_path, :language, :root_cause, :summary,
                            :unified_diff, :patched_code, CAST(:safety_checks AS jsonb),
                            CAST(:sandbox_verification AS jsonb), :pr_branch, :pr_url, :status,
                            :generation_latency_ms, :created_at
                        )
                        ON CONFLICT (id) DO UPDATE SET
                            status = EXCLUDED.status,
                            pr_branch = EXCLUDED.pr_branch,
                            pr_url = EXCLUDED.pr_url
                        """
                    ),
                    {
                        "id": str(patch["patch_id"]),
                        "decision_id": str(patch["decision_id"]),
                        "event_id": str(patch["event_id"]),
                        "repair_provider": patch["repair_provider"],
                        "file_path": patch["file_path"],
                        "language": patch["language"],
                        "root_cause": patch["root_cause"],
                        "summary": patch["summary"],
                        "unified_diff": patch["unified_diff"],
                        "patched_code": patch["patched_code"],
                        "safety_checks": _as_json(patch["safety_checks"]),
                        "sandbox_verification": _as_json(patch["sandbox_verification"]),
                        "pr_branch": patch.get("pr_branch"),
                        "pr_url": patch.get("pr_url"),
                        "status": patch["status"],
                        "generation_latency_ms": float(patch["generation_latency_ms"]),
                        "created_at": _as_dt(patch.get("created_at")),
                    },
                )
                if patch["status"] in {"PR_READY", "PR_OPENED"}:
                    await conn.execute(
                        text(
                            "UPDATE cost_metrics SET verified_pr_created = TRUE WHERE decision_id = CAST(:did AS uuid)"
                        ),
                        {"did": str(patch["decision_id"])},
                    )
        except Exception as exc:
            logger.warning("Failed persisting code patch to PostgreSQL: %s", exc)

    async def upsert_policy(self, proposal: dict[str, Any]) -> None:
        if not self.connected or self._engine is None:
            return
        try:
            async with self._engine.begin() as conn:
                await conn.execute(
                    text(
                        """
                        INSERT INTO sla_policies (
                            id, natural_language_rule, yaml_content, yaml_diff,
                            compiled_rule, git_status, is_active, created_at
                        ) VALUES (
                            CAST(:id AS uuid), :natural_language_rule, :yaml_content, :yaml_diff,
                            CAST(:compiled_rule AS jsonb), :git_status, :is_active, :created_at
                        )
                        ON CONFLICT (id) DO UPDATE SET
                            git_status = EXCLUDED.git_status,
                            is_active = EXCLUDED.is_active
                        """
                    ),
                    {
                        "id": str(proposal["policy_id"]),
                        "natural_language_rule": proposal["natural_language_rule"],
                        "yaml_content": proposal["yaml_content"],
                        "yaml_diff": proposal.get("yaml_diff"),
                        "compiled_rule": _as_json(proposal["compiled_rule"]),
                        "git_status": proposal["git_status"],
                        "is_active": bool(proposal["is_active"]),
                        "created_at": _as_dt(proposal.get("created_at")),
                    },
                )
        except Exception as exc:
            logger.warning("Failed persisting policy proposal to PostgreSQL: %s", exc)

    async def save_audit_log(self, entry: dict[str, Any]) -> None:
        if not self.connected or self._engine is None:
            return
        try:
            async with self._engine.begin() as conn:
                await conn.execute(
                    text(
                        """
                        INSERT INTO audit_logs (
                            id, actor, action_type, entity_type, entity_id,
                            before_state, after_state, created_at
                        ) VALUES (
                            CAST(:id AS uuid), :actor, :action_type, :entity_type, :entity_id,
                            CAST(:before_state AS jsonb), CAST(:after_state AS jsonb), :created_at
                        )
                        ON CONFLICT (id) DO NOTHING
                        """
                    ),
                    {
                        "id": str(entry["id"]),
                        "actor": entry["actor"],
                        "action_type": entry["action_type"],
                        "entity_type": entry["entity_type"],
                        "entity_id": str(entry["entity_id"]),
                        "before_state": _as_json(entry.get("before_state")) if entry.get("before_state") is not None else None,
                        "after_state": _as_json(entry.get("after_state")) if entry.get("after_state") is not None else None,
                        "created_at": _as_dt(entry.get("created_at")),
                    },
                )
        except Exception as exc:
            logger.warning("Failed persisting audit log to PostgreSQL: %s", exc)

    async def save_system_state(self, key: str, value: dict[str, Any]) -> None:
        if not self.connected or self._engine is None:
            return
        try:
            async with self._engine.begin() as conn:
                await conn.execute(
                    text(
                        """
                        INSERT INTO system_state (key, value, updated_at)
                        VALUES (:key, CAST(:value AS jsonb), NOW())
                        ON CONFLICT (key) DO UPDATE SET
                            value = EXCLUDED.value,
                            updated_at = NOW()
                        """
                    ),
                    {"key": key, "value": _as_json(value)},
                )
        except Exception as exc:
            logger.warning("Failed persisting system_state to PostgreSQL: %s", exc)
