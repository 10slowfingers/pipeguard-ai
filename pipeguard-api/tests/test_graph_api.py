from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from app.main import create_app
from app.providers.repair_providers import RawPatchOutput, RepairProviderRegistry
from app.services.dbt_sandbox import DbtSandboxVerifier

REPO_ROOT = Path(__file__).resolve().parents[2]
DBT_PROJECT_DIR = REPO_ROOT / "dbt_project"
POLICY_YAML_PATH = REPO_ROOT / "policies" / "pipeguard_policy.yaml"
INGEST_HEADERS = {"X-PipeGuard-Key": "graph-ingest"}
ADMIN_HEADERS = {"Authorization": "Bearer graph-admin"}

VALID_FCT_REVENUE_SQL = """SELECT
    o.order_date,
    o.region_id,
    SUM(o.gross_amount_usd) AS total_revenue
FROM {{ ref('stg_orders') }} o
WHERE o.status = 'COMPLETED'
GROUP BY 1, 2
"""


class _CapturingRepairProvider:
    provider_id = "openrouter:meta/muse-ember"
    model_name = "meta/muse-ember"
    local_only_code = False

    def __init__(self) -> None:
        self.received_contexts: list[dict[str, Any]] = []

    async def generate_patch(self, repair_context: dict[str, Any]) -> RawPatchOutput:
        self.received_contexts.append(repair_context)
        return RawPatchOutput(
            repair_provider=self.provider_id,
            root_cause="gross_amt_usd kolonu gross_amount_usd olarak değişti.",
            summary="Relate hafızasına uygun olarak region_id korunup gross_amount_usd güncellendi.",
            unified_diff="--- a/models/marts/fct_revenue.sql\n+++ b/models/marts/fct_revenue.sql\n-gross_amt_usd\n+gross_amount_usd",
            patched_code=VALID_FCT_REVENUE_SQL,
            generation_latency_ms=42.0,
        )

    async def compile_policy(self, natural_language_rule: str) -> dict[str, Any]:
        raise RuntimeError("unused")


def _failure_event(run_id: str) -> dict[str, Any]:
    return {
        "timestamp": "2026-12-07T06:00:00Z",
        "hook_phase": "on_failure",
        "orchestrator": "airflow",
        "dag_id": "finance_daily_revenue",
        "task_id": "dbt_run_fct_revenue",
        "dbt_model": "fct_revenue",
        "run_id": run_id,
        "event_type": "SCHEMA_DRIFT",
        "domain": "finance",
        "compute": {"current_tier": "md-8vcpu", "estimated_run_cost_usd": 10.0, "avg_duration_sec": 480},
        "telemetry": {"row_count": 4820, "baseline_row_count": 4820, "volume_multiplier": 1.0},
        "sla": {"deadline_minutes": 60, "business_criticality": "critical", "breach_cost_per_hour": 2500.0},
        "error_context": {
            "error_class": "BinderException",
            "traceback": "Binder Error: column gross_amt_usd not found",
            "file_path": "models/marts/fct_revenue.sql",
            "language": "sql",
            "source_code": VALID_FCT_REVENUE_SQL.replace("gross_amount_usd", "gross_amt_usd"),
            "schema_diff": {
                "table_name": "stg_orders",
                "renamed_columns": {"gross_amt_usd": "gross_amount_usd"},
            },
        },
    }


def test_relate_memory_loop_feeds_rejected_operator_reason_into_next_repair_and_graph_endpoints(
    tmp_path: Path,
) -> None:
    capturing = _CapturingRepairProvider()
    app = create_app(
        repair_registry=RepairProviderRegistry([capturing], active_id=capturing.provider_id),
        sandbox_verifier=DbtSandboxVerifier(DBT_PROJECT_DIR, tmp_path / "sbx"),
        policy_yaml_path=POLICY_YAML_PATH,
        database_url="",
        relate_store_path=str(tmp_path / "relate_store"),
        ingest_key="graph-ingest",
        admin_token="graph-admin",
        autonomy_mode="COPILOT",
    )

    with TestClient(app) as client:
        # 1. Health reports Relate connected
        assert client.get("/health").json()["relate"] == "connected"

        # 2. First failure -> no prior rejection memory yet
        r1 = client.post("/api/v1/events", json=_failure_event("run-1"), headers=INGEST_HEADERS)
        assert r1.status_code == 201
        assert len(capturing.received_contexts) == 1
        assert capturing.received_contexts[0]["graph_memory"]["operator_feedback"] == []

        patches = client.get("/api/v1/patches", headers=ADMIN_HEADERS).json()["items"]
        assert len(patches) == 1
        patch1_id = patches[0]["patch_id"]

        # 3. Operator rejects patch #1 with explicit constraint -> persisted in Relate
        rej = client.post(
            f"/api/v1/patches/{patch1_id}/reject",
            json={"reason": "region_id kolonunu asla silme, CFO paneli bekliyor"},
            headers=ADMIN_HEADERS,
        )
        assert rej.status_code == 200

        # 4. Second failure -> Relate Cypher injects the rejection lesson directly into RepairProvider!
        r2 = client.post("/api/v1/events", json=_failure_event("run-2"), headers=INGEST_HEADERS)
        assert r2.status_code == 201
        assert len(capturing.received_contexts) == 2
        fb_list = capturing.received_contexts[1]["graph_memory"]["operator_feedback"]
        assert len(fb_list) == 1
        assert "region_id kolonunu asla silme" in fb_list[0]["reason"]

        patches2 = client.get("/api/v1/patches", headers=ADMIN_HEADERS).json()["items"]
        patch2 = next(p for p in patches2 if p["patch_id"] != patch1_id)
        assert len(patch2["graph_memory_used"]["operator_feedback"]) == 1

        # 5. Graph overview, model blast-radius context & ask endpoint
        ov = client.get("/api/v1/graph/overview", headers=ADMIN_HEADERS).json()
        assert ov["engine"] == "neo4j-relate"
        assert ov["counts"]["feedbacks"] >= 1
        assert ov["counts"]["patches"] >= 2

        ctx = client.get("/api/v1/graph/context/stg_orders", headers=ADMIN_HEADERS).json()
        assert ctx["blast_radius"]["total_blast_radius_usd_per_hr"] >= 7500.0

        ask = client.post(
            "/api/v1/graph/ask",
            json={"question": "reddedilen dersler", "preset_id": "rejected_lessons"},
            headers=ADMIN_HEADERS,
        ).json()
        assert ask["error"] is None
        assert any("region_id kolonunu asla silme" in row["reason"] for row in ask["rows"])
