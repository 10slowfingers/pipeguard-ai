from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.providers.base import FailureEvaluation, PreFlightEvaluation
from app.providers.repair_providers import RawPatchOutput, RepairProviderRegistry
from app.services.cost_formula import ActionProbability
from app.services.dbt_sandbox import DbtSandboxVerifier
from app.services.git_pr_service import GitPRService
from app.services.manifest_lineage import ManifestLineageResolver
from app.services.yaml_policy_engine import YamlPolicyEngine

REPO_ROOT = Path(__file__).resolve().parents[2]
DBT_PROJECT_DIR = REPO_ROOT / "dbt_project"
INGEST_HEADERS = {"X-PipeGuard-Key": "ingest-secret"}
ADMIN_HEADERS = {"Authorization": "Bearer admin-secret"}


class _FakeDecisionProvider:
    provider_name = "gemini-decision-1"

    async def evaluate_pre_flight(self, metadata: dict[str, Any]) -> PreFlightEvaluation:
        return PreFlightEvaluation(
            provider_name=self.provider_name,
            probs={
                "RUN_NOW": ActionProbability(0.62, 0.94),
                "DEFER": ActionProbability(0.98, 0.97),
                "DOWNGRADE": ActionProbability(0.89, 0.95),
                "SCALE_UP": ActionProbability(0.04, 0.96),
            },
            sla_risk_score=8.9,
            latency_ms=180.0,
            output_tokens=0,
        )

    async def evaluate_failure(self, metadata: dict[str, Any]) -> FailureEvaluation:
        return FailureEvaluation(
            provider_name=self.provider_name,
            is_code_error=True,
            confidence=0.96,
            latency_ms=145.0,
            output_tokens=0,
        )


class _StubRepairProvider:
    def __init__(self, provider_id: str, model_name: str, local_only_code: bool, valid_sql: bool = True) -> None:
        self.provider_id = provider_id
        self.model_name = model_name
        self.local_only_code = local_only_code
        self.valid_sql = valid_sql

    async def generate_patch(self, repair_context: dict[str, Any]) -> RawPatchOutput:
        if self.valid_sql:
            patched = (
                "SELECT\n"
                "    o.order_date,\n"
                "    o.region_id,\n"
                "    SUM(o.gross_amount_usd) AS total_revenue\n"
                "FROM {{ ref('stg_orders') }} o\n"
                "WHERE o.status = 'COMPLETED'\n"
                "GROUP BY 1, 2\n"
            )
            diff = "--- a/models/marts/fct_revenue.sql\n+++ b/models/marts/fct_revenue.sql\n@@ -1 +1 @@\n-gross_amt_usd\n+gross_amount_usd\n"
        else:
            patched = (
                "SELECT o.order_date, o.region_id, CAST(NULL AS DOUBLE) AS total_revenue\n"
                "FROM {{ ref('stg_orders') }} o GROUP BY 1, 2\n"
            )
            diff = "--- a/models/marts/fct_revenue.sql\n+++ b/models/marts/fct_revenue.sql\n@@ -1 +1 @@\n-old\n+NULL\n"
        return RawPatchOutput(
            repair_provider=self.provider_id,
            root_cause="Renamed column gross_amt_usd -> gross_amount_usd.",
            summary="Fix gross_amount_usd reference in fct_revenue.sql",
            unified_diff=diff,
            patched_code=patched,
            generation_latency_ms=320.0,
            input_tokens=400,
            output_tokens=150,
        )

    async def compile_policy(self, natural_language_rule: str) -> dict[str, Any]:
        return {
            "id": "no_friday_marketing_scale_up",
            "description": natural_language_rule,
            "when": {"days_of_week": ["FRIDAY"], "domains": ["marketing"], "proposed_action": "SCALE_UP"},
            "then": {"override_action": "DEFER", "reason": "Cuma marketing kuralı"},
        }


@pytest.fixture(scope="module")
def shared_lineage(tmp_path_factory: pytest.TempPathFactory) -> ManifestLineageResolver:
    return ManifestLineageResolver.from_dbt_project(
        dbt_project_dir=DBT_PROJECT_DIR,
        work_dir=tmp_path_factory.mktemp("cp-dbt"),
    )


def _build_client(
    tmp_path: Path,
    lineage: ManifestLineageResolver,
    valid_sql: bool = True,
    autonomy_mode: str = "COPILOT",
) -> tuple[TestClient, Path]:
    policy_file = tmp_path / "pipeguard_policy.yaml"
    policy_file.write_text("version: 1\npolicies: []\n", encoding="utf-8")

    cloud = _StubRepairProvider("openrouter:meta/muse-spark-open", "meta/muse-spark-open", False, valid_sql)
    local = _StubRepairProvider("local:muse-glimmer", "muse-glimmer", True, valid_sql)
    registry = RepairProviderRegistry(providers=[cloud, local], active_id=cloud.provider_id)

    app = create_app(
        decision_provider=_FakeDecisionProvider(),
        repair_registry=registry,
        sandbox_verifier=DbtSandboxVerifier(dbt_project_dir=DBT_PROJECT_DIR, sandbox_root=tmp_path / "sbx"),
        git_pr_service=GitPRService(),
        lineage_resolver=lineage,
        policy_engine=YamlPolicyEngine.from_file(policy_file),
        policy_yaml_path=policy_file,
        ingest_key="ingest-secret",
        admin_token="admin-secret",
        autonomy_mode=autonomy_mode,
    )
    return TestClient(app), policy_file


def _failure_event(event_id: str) -> dict[str, Any]:
    return {
        "event_id": event_id,
        "timestamp": "2026-12-07T06:10:00Z",
        "hook_phase": "on_failure",
        "orchestrator": "airflow",
        "dag_id": "finance_daily_close",
        "task_id": "dbt_run_fct_revenue",
        "dbt_model": "fct_revenue",
        "run_id": f"run-{event_id[:8]}",
        "event_type": "SCHEMA_DRIFT",
        "domain": "finance",
        "compute": {"current_tier": "lg-16vcpu", "estimated_run_cost_usd": 18.4, "avg_duration_sec": 420},
        "telemetry": {"row_count": 4820, "baseline_row_count": 4820, "volume_multiplier": 1.0},
        "sla": {"deadline_minutes": 45, "business_criticality": "critical"},
        "error_context": {
            "error_class": "DatabaseError",
            "traceback": 'column "gross_amt_usd" does not exist',
            "file_path": "models/marts/fct_revenue.sql",
            "language": "sql",
            "source_code": "SELECT SUM(o.gross_amt_usd) FROM {{ ref('stg_orders') }} o",
        },
    }


def test_admin_endpoints_reject_ingest_key_and_unauthenticated_calls(
    tmp_path: Path, shared_lineage: ManifestLineageResolver
) -> None:
    client, _ = _build_client(tmp_path, shared_lineage)

    assert client.put("/api/v1/autonomy", json={"mode": "AUTOPILOT"}).status_code == 401
    assert client.put("/api/v1/autonomy", json={"mode": "AUTOPILOT"}, headers=INGEST_HEADERS).status_code == 401
    assert client.put("/api/v1/providers", json={"repair_provider": "local:muse-glimmer"}).status_code == 401


def test_passing_on_failure_repair_produces_pr_ready_patch_and_opens_pr(
    tmp_path: Path, shared_lineage: ManifestLineageResolver
) -> None:
    client, _ = _build_client(tmp_path, shared_lineage, valid_sql=True)

    res = client.post(
        "/api/v1/events",
        json=_failure_event("11111111-1111-4111-8111-111111111111"),
        headers=INGEST_HEADERS,
    )
    assert res.status_code == 201
    assert res.json()["decision"]["action"] == "REPAIR_CODE"

    patches = client.get("/api/v1/patches", headers=ADMIN_HEADERS).json()["items"]
    assert len(patches) == 1
    patch = patches[0]
    assert patch["status"] == "PR_READY"
    assert patch["pr_url"] is None
    assert patch["sandbox_verification"]["passed"] is True
    assert patch["safety_checks"]["eligible_for_pr"] is True

    opened = client.post(
        f"/api/v1/patches/{patch['patch_id']}/open-pr",
        json={},
        headers=ADMIN_HEADERS,
    )
    assert opened.status_code == 200
    assert opened.json()["status"] == "PR_OPENED"
    assert opened.json()["pr_branch"].startswith("pipeguard/fix-fct-revenue-")

    dl = client.get(f"/api/v1/patches/{patch['patch_id']}/download", headers=ADMIN_HEADERS)
    assert dl.status_code == 200
    assert "+gross_amount_usd" in dl.text


def test_failing_dbt_sandbox_escalates_to_human_and_blocks_pr_endpoint(
    tmp_path: Path, shared_lineage: ManifestLineageResolver
) -> None:
    client, _ = _build_client(tmp_path, shared_lineage, valid_sql=False)

    res = client.post(
        "/api/v1/events",
        json=_failure_event("22222222-2222-4222-8222-222222222222"),
        headers=INGEST_HEADERS,
    )
    assert res.status_code == 201

    patches = client.get("/api/v1/patches", headers=ADMIN_HEADERS).json()["items"]
    assert len(patches) == 1
    patch = patches[0]
    assert patch["status"] == "ESCALATED_TO_HUMAN"
    assert patch["pr_url"] is None
    assert patch["safety_checks"]["eligible_for_pr"] is False

    # Refuses to open a PR for a patch that failed dbt build
    blocked = client.post(
        f"/api/v1/patches/{patch['patch_id']}/open-pr",
        json={},
        headers=ADMIN_HEADERS,
    )
    assert blocked.status_code == 409


def test_provider_switch_policy_yaml_pr_merge_calibration_metrics_and_ws_stream(
    tmp_path: Path, shared_lineage: ManifestLineageResolver
) -> None:
    client, policy_file = _build_client(tmp_path, shared_lineage)

    # 1. Switch RepairProvider to local Apache 2.0 Glimmer
    sw = client.put(
        "/api/v1/providers",
        json={"repair_provider": "local:muse-glimmer"},
        headers=ADMIN_HEADERS,
    )
    assert sw.status_code == 200
    assert sw.json()["repair_provider"] == "local:muse-glimmer"
    assert client.get("/health").json()["repair_provider"] == "local:muse-glimmer"

    # 2. Policy PR: create PENDING_MERGE (file untouched) -> merge (file updated + SHA changes)
    prev = client.post(
        "/api/v1/policies/preview",
        json={"natural_language_rule": "Cuma günleri marketing büyütme"},
        headers=ADMIN_HEADERS,
    )
    assert prev.status_code == 200
    assert "no_friday_marketing_scale_up" in prev.json()["yaml_diff"]

    proposed = client.post(
        "/api/v1/policies",
        json={"natural_language_rule": "Cuma günleri marketing büyütme"},
        headers=ADMIN_HEADERS,
    )
    assert proposed.status_code == 201
    prop_body = proposed.json()
    assert prop_body["git_status"] == "PENDING_MERGE"
    assert "no_friday_marketing_scale_up" not in policy_file.read_text(encoding="utf-8")

    merged = client.post(
        f"/api/v1/policies/{prop_body['policy_id']}/merge",
        headers=ADMIN_HEADERS,
    )
    assert merged.status_code == 200
    assert merged.json()["git_status"] == "MERGED"
    assert "no_friday_marketing_scale_up" in policy_file.read_text(encoding="utf-8")

    # 3. WebSocket live broadcast + calibration + metrics + shadow report + CSV export + audit log
    with client.websocket_connect("/ws/stream", headers=ADMIN_HEADERS) as ws:
        pre_ev = {
            "event_id": "33333333-3333-4333-8333-333333333333",
            "timestamp": "2026-12-07T05:15:10Z",
            "hook_phase": "pre_execute",
            "orchestrator": "airflow",
            "dag_id": "risk_hourly",
            "task_id": "dbt_run_fraud_features",
            "dbt_model": "fraud_features",
            "run_id": "run-ws-1",
            "event_type": "VOLUME_SPIKE",
            "domain": "fraud",
            "compute": {"current_tier": "md-8vcpu", "estimated_run_cost_usd": 12.0, "avg_duration_sec": 900},
            "telemetry": {"row_count": 18000000, "baseline_row_count": 4800000, "volume_multiplier": 3.75},
            "sla": {"deadline_minutes": 45, "business_criticality": "critical"},
        }
        ev_res = client.post("/api/v1/events", json=pre_ev, headers=INGEST_HEADERS)
        assert ev_res.status_code == 201
        msg1 = ws.receive_json()
        assert msg1["type"] == "decision.created"

    sim = client.post(
        "/api/v1/calibration/simulate",
        json={"confidence_threshold": 0.99},
        headers=ADMIN_HEADERS,
    )
    assert sim.status_code == 200
    assert sim.json()["evaluated_decisions"] == 1
    assert sim.json()["pending_approval_count"] == 1

    summary = client.get("/api/v1/metrics/summary", headers=ADMIN_HEADERS)
    assert summary.status_code == 200
    assert "avg_decision_latency_ms" in summary.json()

    shadow = client.get("/api/v1/shadow-report", headers=ADMIN_HEADERS)
    assert shadow.status_code == 200
    assert "total_decisions_evaluated" in shadow.json()

    # 4. Locale defaults to en and switches cleanly to tr
    loc_get = client.get("/api/v1/locale", headers=ADMIN_HEADERS)
    assert loc_get.status_code == 200
    assert loc_get.json()["locale"] == "en"

    loc_put = client.put("/api/v1/locale", json={"locale": "tr"}, headers=ADMIN_HEADERS)
    assert loc_put.status_code == 200
    assert loc_put.json()["locale"] == "tr"
    assert client.get("/api/v1/locale", headers=ADMIN_HEADERS).json()["locale"] == "tr"

    loc_bad = client.put("/api/v1/locale", json={"locale": "fr"}, headers=ADMIN_HEADERS)
    assert loc_bad.status_code == 422

    csv_res = client.get("/api/v1/metrics/export?format=csv", headers=ADMIN_HEADERS)
    assert csv_res.status_code == 200
    assert "decision_id" in csv_res.text

    audit = client.get("/api/v1/audit-logs", headers=ADMIN_HEADERS).json()["items"]
    action_types = {a["action_type"] for a in audit}
    assert {"PROVIDER_CHANGED", "POLICY_MERGED"} <= action_types
