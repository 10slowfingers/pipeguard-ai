from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from app.schemas.events import (
    ComputeSpec,
    DecisionResult,
    DirectivesOut,
    EventDecisionResponse,
    PipelineEvent,
    SlaSpec,
    TelemetrySpec,
)
from app.services.manifest_lineage import ManifestLineageResolver
from app.services.relate_graph import RelateGraphStore
from app.services.yaml_policy_engine import YamlPolicyEngine

REPO_ROOT = Path(__file__).resolve().parents[2]
DBT_PROJECT_DIR = REPO_ROOT / "dbt_project"
POLICY_YAML_PATH = REPO_ROOT / "policies" / "pipeguard_policy.yaml"


def _sample_record(model: str = "fct_diamond_valuation", hook_phase: str = "on_failure") -> EventDecisionResponse:
    ev_id = uuid4()
    dec_id = uuid4()
    now = datetime.now(timezone.utc)
    ev = PipelineEvent(
        event_id=ev_id,
        timestamp=now,
        hook_phase=hook_phase,  # type: ignore[arg-type]
        orchestrator="airflow",
        dag_id="diamonds_pricing_pipeline",
        task_id=f"dbt_run_{model}",
        dbt_model=model,
        run_id=f"relate-test-{uuid4().hex[:6]}",
        event_type="SQL_ERROR" if hook_phase == "on_failure" else "VOLUME_SPIKE",
        domain="retail_pricing",
        compute=ComputeSpec(current_tier="md-8vcpu", estimated_run_cost_usd=12.0, avg_duration_sec=600),
        telemetry=TelemetrySpec(row_count=53_940, baseline_row_count=53_940, volume_multiplier=1.0),
        sla=SlaSpec(deadline_minutes=180, business_criticality="deferrable", breach_cost_per_hour=0.0),
    )
    dec = DecisionResult(
        decision_id=dec_id,
        event_id=ev_id,
        decision_provider="gemini-decision-1",
        action="REPAIR_CODE" if hook_phase == "on_failure" else "DEFER",
        sla_risk_score=5.0,
        confidence=0.94,
        latency_ms=210.0,
        output_tokens=0,
        autonomy_mode="COPILOT",
        execution_status="PENDING_APPROVAL",
        policy_version_sha="sha256:test",
        cost_breakdown=[],
        directives=DirectivesOut(applied=False, execute_immediately=True, target_tier="md-8vcpu", defer_seconds=0),
        estimated_cost_delta_usd=0.0,
        rationale_factors=[],
        created_at=now,
    )
    return EventDecisionResponse(event=ev, decision=dec)


def test_relate_syncs_manifest_lineage_and_computes_multihop_blast_radius(tmp_path: Path) -> None:
    lineage = ManifestLineageResolver.from_dbt_project(
        dbt_project_dir=DBT_PROJECT_DIR,
        work_dir=tmp_path / "dbt-parse",
    )
    policy_engine = YamlPolicyEngine.from_file(POLICY_YAML_PATH)

    store = RelateGraphStore(":memory:")
    try:
        store.sync_lineage(lineage)
        store.sync_policies(policy_engine._policies)

        blast = store.get_blast_radius("stg_orders")
        downstream_names = {d["model"] for d in blast["downstream"]}
        assert "fraud_features" in downstream_names
        assert "fct_revenue" in downstream_names
        # fraud_features ($5000/hr) + fct_revenue ($2500/hr) = $7500/hr total exposure
        assert blast["total_blast_radius_usd_per_hr"] >= 7500.0
        assert blast["query_ms"] >= 0.0
        assert "FEEDS" in blast["cypher"]

        overview = store.get_overview()
        assert overview["counts"]["models"] >= 10
        assert overview["counts"]["policies"] >= 1
        assert len(overview["edges"]) >= 6
    finally:
        store.close()


def test_relate_episodic_memory_persists_rejection_lessons_across_reopen(tmp_path: Path) -> None:
    store_dir = tmp_path / "relate_store"
    lineage = ManifestLineageResolver.from_dbt_project(
        dbt_project_dir=DBT_PROJECT_DIR,
        work_dir=tmp_path / "dbt-parse",
    )

    store1 = RelateGraphStore(str(store_dir))
    store1.sync_lineage(lineage)
    rec = _sample_record("fct_diamond_valuation", "on_failure")
    store1.record_event_decision(rec)

    patch_id = str(uuid4())
    store1.record_patch(
        {
            "patch_id": patch_id,
            "decision_id": str(rec.decision.decision_id),
            "event_id": str(rec.event.event_id),
            "repair_provider": "openrouter:meta/muse-ember",
            "file_path": "models/marts/fct_diamond_valuation.sql",
            "status": "PR_READY",
            "root_cause": "wholesale_margin_pct missing",
            "summary": "Removed AVG(wholesale_margin_pct)",
            "sandbox_verification": {"passed": True, "row_diff_pct": 0.0},
            "safety_checks": {"warnings": ["Çıktı kolonu eksildi (avg_margin_pct)"]},
            "created_at": datetime.now(timezone.utc).isoformat(),
        },
        dbt_model="fct_diamond_valuation",
    )
    store1.record_feedback(
        target_type="patch",
        target_id=patch_id,
        verdict="REJECTED",
        reason="avg_margin_pct kolonunu silme, CFO dashboard bekliyor; 0.0 fallback kullan",
        actor="operator",
    )
    store1.close()

    # Reopen durable Relate store from disk and verify memory retrieval
    store2 = RelateGraphStore(str(store_dir))
    try:
        mem = store2.get_repair_memory("fct_diamond_valuation")
        assert len(mem["operator_feedback"]) == 1
        fb = mem["operator_feedback"][0]
        assert fb["verdict"] == "REJECTED"
        assert "avg_margin_pct kolonunu silme" in fb["reason"]
        assert mem["query_ms"] >= 0.0

        # Preset ask query retrieves rejected lessons cleanly
        ask_res = store2.ask(question="Operatör red dersleri", preset_id="rejected_lessons")
        assert len(ask_res["rows"]) == 1
        assert "avg_margin_pct" in ask_res["rows"][0]["reason"]

        # Direct mutating Cypher via ask() must be blocked
        blocked = store2.ask(question="MATCH (n) DETACH DELETE n")
        assert blocked["error"] is not None
    finally:
        store2.close()
