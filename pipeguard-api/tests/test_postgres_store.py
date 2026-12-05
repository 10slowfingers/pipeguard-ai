from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.schemas.events import (
    ComputeSpec,
    DecisionResult,
    DirectivesOut,
    EventDecisionResponse,
    PipelineEvent,
    SlaSpec,
    TelemetrySpec,
)
from app.services.db_store import PostgresStore

REPO_ROOT = Path(__file__).resolve().parents[2]
POLICY_YAML_PATH = REPO_ROOT / "policies" / "pipeguard_policy.yaml"


def _sample_record(run_id: str = "pg-test-1") -> EventDecisionResponse:
    event_id = uuid4()
    decision_id = uuid4()
    now = datetime.now(timezone.utc)
    event = PipelineEvent(
        event_id=event_id,
        timestamp=now,
        hook_phase="pre_execute",
        orchestrator="airflow",
        dag_id="risk_hourly_scoring",
        task_id="dbt_run_fraud_features",
        dbt_model="fraud_features",
        run_id=run_id,
        try_number=1,
        event_type="VOLUME_SPIKE",
        environment="production",
        source_mode="demo",
        domain="fraud",
        compute=ComputeSpec(current_tier="md-8vcpu", estimated_run_cost_usd=12.0, avg_duration_sec=900),
        telemetry=TelemetrySpec(row_count=18_000_000, baseline_row_count=4_800_000, volume_multiplier=3.75),
        sla=SlaSpec(deadline_minutes=45, business_criticality="critical", breach_cost_per_hour=5000.0),
    )
    event.idempotency_key = event.resolved_idempotency_key()
    decision = DecisionResult(
        decision_id=decision_id,
        event_id=event_id,
        decision_provider="heuristic-fallback",
        action="SCALE_UP",
        sla_risk_score=8.9,
        confidence=0.93,
        latency_ms=2.1,
        output_tokens=0,
        autonomy_mode="COPILOT",
        execution_status="PENDING_APPROVAL",
        policy_version_sha="sha256:test",
        cost_breakdown=[],
        policy_override=None,
        directives=DirectivesOut(
            applied=False,
            execute_immediately=True,
            target_tier="md-8vcpu",
            defer_seconds=0,
        ),
        estimated_cost_delta_usd=-12.0,
        rationale_factors=["formula_winner:SCALE_UP"],
        created_at=now,
    )
    return EventDecisionResponse(event=event, decision=decision)


async def test_postgres_store_fails_open_when_database_unreachable() -> None:
    store = PostgresStore("postgresql+asyncpg://pipeguard:bad@127.0.0.1:59999/pipeguard")
    connected = await store.connect()
    assert connected is False
    assert store.connected is False

    # All write helpers must be safe no-ops when disconnected
    rec = _sample_record("offline-1")
    await store.save_event_decision(rec)
    await store.update_decision_status(rec.decision)
    await store.save_system_state("autonomy_mode", {"mode": "AUTOPILOT", "confidence_threshold": 0.85})
    await store.close()


def test_health_reports_disconnected_db_gracefully_in_memory_mode() -> None:
    app = create_app(
        policy_yaml_path=POLICY_YAML_PATH,
        database_url="",
        ingest_key="k",
        admin_token="t",
    )
    with TestClient(app) as client:
        res = client.get("/health")
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "ok"
        assert body["db"] == "in-memory"


@pytest.mark.skipif(
    not os.getenv("PIPEGUARD_TEST_DATABASE_URL"),
    reason="Set PIPEGUARD_TEST_DATABASE_URL to run live PostgreSQL 16 integration test",
)
async def test_postgres_store_full_roundtrip_and_restart_hydration() -> None:
    db_url = os.environ["PIPEGUARD_TEST_DATABASE_URL"]
    store = PostgresStore(db_url)
    assert await store.connect() is True

    try:
        run_tag = f"pg-roundtrip-{uuid4().hex[:8]}"
        rec = _sample_record(run_tag)
        await store.save_event_decision(rec)

        rec.decision.execution_status = "APPROVED"
        rec.decision.directives.applied = True
        await store.update_decision_status(rec.decision)

        patch_id = str(uuid4())
        patch = {
            "patch_id": patch_id,
            "decision_id": str(rec.decision.decision_id),
            "event_id": str(rec.event.event_id),
            "repair_provider": "local:muse-glimmer",
            "file_path": "models/marts/fct_revenue.sql",
            "language": "sql",
            "root_cause": "Column renamed",
            "summary": "Rename gross_amt_usd",
            "unified_diff": "-old\n+new",
            "patched_code": "SELECT 1",
            "safety_checks": {"syntax_valid": True, "non_destructive": True, "eligible_for_pr": True, "warnings": []},
            "sandbox_verification": {"engine": "dbt-duckdb", "passed": True, "row_diff_pct": 0.0},
            "pr_branch": "pipeguard/fix-fct-revenue",
            "pr_url": None,
            "status": "PR_READY",
            "generation_latency_ms": 420.0,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        await store.upsert_patch(patch)

        policy_id = str(uuid4())
        proposal = {
            "policy_id": policy_id,
            "natural_language_rule": "Hafta sonu büyütme yapma",
            "yaml_content": "- id: test_rule\n",
            "yaml_diff": "+- id: test_rule\n",
            "compiled_rule": {"id": "test_rule", "when": {}, "then": {"override_action": "DEFER"}},
            "git_status": "MERGED",
            "is_active": True,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        await store.upsert_policy(proposal)

        audit_id = str(uuid4())
        await store.save_audit_log(
            {
                "id": audit_id,
                "actor": "operator",
                "action_type": "AUTONOMY_CHANGED",
                "entity_type": "system_state",
                "entity_id": "autonomy_mode",
                "before_state": {"mode": "COPILOT"},
                "after_state": {"mode": "AUTOPILOT"},
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        await store.save_system_state(
            "autonomy_mode",
            {"mode": "AUTOPILOT", "confidence_threshold": 0.88},
        )

        # Simulate fresh API restart hydrating from PostgreSQL
        fresh_state = SimpleNamespace(
            autonomy_mode="COPILOT",
            confidence_threshold=0.85,
            repair_registry=None,
            event_log=[],
            decisions_by_key={},
            patches_by_id={},
            policy_proposals={},
            audit_logs=[],
        )
        await store.hydrate_state(fresh_state)

        assert fresh_state.autonomy_mode == "AUTOPILOT"
        assert fresh_state.confidence_threshold == 0.88
        assert rec.event.resolved_idempotency_key() in fresh_state.decisions_by_key
        restored = fresh_state.decisions_by_key[rec.event.resolved_idempotency_key()]
        assert restored.decision.execution_status == "APPROVED"
        assert patch_id in fresh_state.patches_by_id
        assert policy_id in fresh_state.policy_proposals
        assert any(a["id"] == audit_id for a in fresh_state.audit_logs)
    finally:
        await store.close()


@pytest.mark.skipif(
    not os.getenv("PIPEGUARD_TEST_DATABASE_URL"),
    reason="Set PIPEGUARD_TEST_DATABASE_URL to run live PostgreSQL 16 integration test",
)
def test_fastapi_lifespan_persists_events_and_autonomy_across_restart() -> None:
    db_url = os.environ["PIPEGUARD_TEST_DATABASE_URL"]
    run_id = f"restart-e2e-{uuid4().hex[:8]}"

    app1 = create_app(
        policy_yaml_path=POLICY_YAML_PATH,
        database_url=db_url,
        ingest_key="k",
        admin_token="t",
    )
    with TestClient(app1) as client1:
        assert client1.get("/health").json()["db"] == "connected"
        res = client1.post(
            "/api/v1/events",
            headers={"X-PipeGuard-Key": "k"},
            json={
                "timestamp": "2026-12-07T05:15:10Z",
                "hook_phase": "pre_execute",
                "orchestrator": "airflow",
                "dag_id": "risk_hourly_scoring",
                "task_id": "dbt_run_fraud_features",
                "dbt_model": "fraud_features",
                "run_id": run_id,
                "event_type": "VOLUME_SPIKE",
                "domain": "fraud",
                "compute": {"current_tier": "md-8vcpu", "estimated_run_cost_usd": 12.0, "avg_duration_sec": 900},
                "telemetry": {"row_count": 18_000_000, "baseline_row_count": 4_800_000, "volume_multiplier": 3.75},
                "sla": {"deadline_minutes": 45, "business_criticality": "critical", "breach_cost_per_hour": 5000.0},
            },
        )
        assert res.status_code == 201
        client1.put(
            "/api/v1/autonomy",
            headers={"Authorization": "Bearer t"},
            json={"mode": "SHADOW", "confidence_threshold": 0.9},
        )

    # Fresh FastAPI instance hydrates state from PostgreSQL 16
    app2 = create_app(
        policy_yaml_path=POLICY_YAML_PATH,
        database_url=db_url,
        ingest_key="k",
        admin_token="t",
    )
    with TestClient(app2) as client2:
        assert client2.get("/health").json()["db"] == "connected"
        assert client2.get("/api/v1/autonomy", headers={"Authorization": "Bearer t"}).json()["mode"] == "SHADOW"
        events = client2.get("/api/v1/events?limit=50").json()["items"]
        assert any(item["event"]["run_id"] == run_id for item in events)
