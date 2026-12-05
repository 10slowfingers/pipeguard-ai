from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import httpx
from fastapi.testclient import TestClient

from app.main import create_app
from app.services.dbt_sandbox import DbtSandboxVerifier

REPO_ROOT = Path(__file__).resolve().parents[2]
DBT_PROJECT_DIR = REPO_ROOT / "dbt_project"
POLICY_YAML_PATH = REPO_ROOT / "policies" / "pipeguard_policy.yaml"

for extra_dir in (REPO_ROOT / "dag-simulator", REPO_ROOT / "integrations"):
    if str(extra_dir) not in sys.path:
        sys.path.insert(0, str(extra_dir))

from pipeguard_airflow import PipeGuardAirflowClient, PipeGuardConfig  # noqa: E402
from simulator.scenarios import build_demo_showcase_batch  # noqa: E402


def test_full_six_scene_demo_showcase_runs_end_to_end_with_real_dbt_sandbox(
    tmp_path: Path,
) -> None:
    app = create_app(
        sandbox_verifier=DbtSandboxVerifier(
            dbt_project_dir=DBT_PROJECT_DIR,
            sandbox_root=tmp_path / "sandbox",
        ),
        policy_yaml_path=POLICY_YAML_PATH,
        ingest_key="e2e-ingest",
        admin_token="e2e-admin",
        autonomy_mode="COPILOT",
    )
    client = TestClient(app)
    ingest_headers = {"X-PipeGuard-Key": "e2e-ingest"}
    admin_headers = {"Authorization": "Bearer e2e-admin"}

    batch = build_demo_showcase_batch(seq=1)
    responses = [client.post("/api/v1/events", json=ev, headers=ingest_headers) for ev in batch]
    assert all(r.status_code == 201 for r in responses)

    # Scene 1: Critical fraud spike -> SCALE_UP
    assert responses[0].json()["decision"]["action"] == "SCALE_UP"

    # Scene 2: Deferrable marketing -> DEFER
    assert responses[1].json()["decision"]["action"] == "DEFER"

    # Scene 3: Untagged stg_orders -> inherits critical ($5000/hr) from fraud_features via manifest.json
    s3 = responses[2].json()
    assert s3["event"]["sla"]["inherited_from"] == "fraud_features"
    assert s3["event"]["sla"]["breach_cost_per_hour"] == 5000.0
    assert s3["decision"]["action"] == "SCALE_UP"

    # Scene 4: Saturday non-finance spike -> blocked by deterministic YAML policy
    s4 = responses[3].json()["decision"]
    assert s4["policy_override"] is not None
    assert s4["policy_override"]["policy_id"] == "no_weekend_scale_up_non_finance"
    assert s4["action"] != "SCALE_UP"

    # Scenes 5 & 6: Real dbt build passes for rename fix, fails & escalates for unresolvable SQL
    patches = client.get("/api/v1/patches", headers=admin_headers).json()["items"]
    assert len(patches) == 2

    by_status = {p["status"]: p for p in patches}
    assert "PR_READY" in by_status
    assert "ESCALATED_TO_HUMAN" in by_status

    passing = by_status["PR_READY"]
    assert passing["sandbox_verification"]["passed"] is True
    assert passing["sandbox_verification"]["row_diff_pct"] == 0.0
    assert passing["safety_checks"]["eligible_for_pr"] is True

    failing = by_status["ESCALATED_TO_HUMAN"]
    assert failing["sandbox_verification"]["passed"] is False
    assert failing["safety_checks"]["eligible_for_pr"] is False
    assert failing["pr_url"] is None

    # Airflow plugin pre_execute against the live FastAPI app
    plugin_sync = PipeGuardAirflowClient(
        config=PipeGuardConfig(api_url="http://testserver", ingest_key="e2e-ingest"),
        http_client=httpx.Client(
            transport=httpx.MockTransport(
                lambda req: httpx.Response(
                    status_code=(
                        r := client.post(
                            req.url.path,
                            content=req.content,
                            headers=dict(req.headers),
                        )
                    ).status_code,
                    content=r.content,
                    headers=dict(r.headers),
                )
            )
        ),
    )

    ctx = {
        "dag": SimpleNamespace(dag_id="airflow_live_dag"),
        "task": SimpleNamespace(
            task_id="dbt_run_marketing_weekly",
            params={
                "dbt_model": "marketing_weekly",
                "domain": "marketing",
                "current_tier": "md-8vcpu",
                "avg_duration_sec": 600,
                "row_count": 1_000_000,
                "baseline_row_count": 1_000_000,
                "deadline_minutes": 180,
                "business_criticality": "deferrable",
                "breach_cost_per_hour": 0.0,
            },
        ),
        "run_id": "airflow-e2e-run-1",
    }
    directives = plugin_sync.pre_execute(ctx)
    assert directives.action == "DEFER"
    assert directives.applied is True
    assert directives.defer_seconds > 0
