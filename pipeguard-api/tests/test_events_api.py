from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.providers.base import FailureEvaluation, PreFlightEvaluation
from app.services.cost_formula import ActionProbability
from app.services.manifest_lineage import ManifestLineageResolver
from app.services.yaml_policy_engine import YamlPolicyEngine

REPO_ROOT = Path(__file__).resolve().parents[2]
DBT_PROJECT_DIR = REPO_ROOT / "dbt_project"
POLICY_YAML_PATH = REPO_ROOT / "policies" / "pipeguard_policy.yaml"
INGEST_HEADERS = {"X-PipeGuard-Key": "test-ingest-key"}


class _FakeDecisionProvider:
    provider_name = "gemini-decision-1"

    def __init__(self, fail_with: Exception | None = None) -> None:
        self.calls: list[dict[str, Any]] = []
        self.fail_with = fail_with

    async def evaluate_pre_flight(self, metadata: dict[str, Any]) -> PreFlightEvaluation:
        self.calls.append(metadata)
        if self.fail_with:
            raise self.fail_with
        model = metadata.get("dbt_model")
        if model == "marketing_weekly":
            return PreFlightEvaluation(
                provider_name=self.provider_name,
                probs={
                    "RUN_NOW": ActionProbability(0.03, 0.96),
                    "DEFER": ActionProbability(0.05, 0.95),
                    "DOWNGRADE": ActionProbability(0.08, 0.94),
                    "SCALE_UP": ActionProbability(0.01, 0.97),
                },
                sla_risk_score=1.4,
                latency_ms=162.0,
                output_tokens=0,
            )
        return PreFlightEvaluation(
            provider_name=self.provider_name,
            probs={
                "RUN_NOW": ActionProbability(0.62, 0.94),
                "DEFER": ActionProbability(0.98, 0.97),
                "DOWNGRADE": ActionProbability(0.89, 0.95),
                "SCALE_UP": ActionProbability(0.04, 0.96),
            },
            sla_risk_score=8.9,
            latency_ms=184.0,
            output_tokens=0,
        )

    async def evaluate_failure(self, metadata: dict[str, Any]) -> FailureEvaluation:
        self.calls.append(metadata)
        return FailureEvaluation(
            provider_name=self.provider_name,
            is_code_error=True,
            confidence=0.95,
            latency_ms=150.0,
            output_tokens=0,
        )


@pytest.fixture(scope="module")
def shared_lineage(tmp_path_factory: pytest.TempPathFactory) -> ManifestLineageResolver:
    return ManifestLineageResolver.from_dbt_project(
        dbt_project_dir=DBT_PROJECT_DIR,
        work_dir=tmp_path_factory.mktemp("api-dbt"),
    )


def _make_client(
    lineage: ManifestLineageResolver,
    provider: _FakeDecisionProvider,
    autonomy_mode: str = "COPILOT",
) -> TestClient:
    app = create_app(
        decision_provider=provider,
        lineage_resolver=lineage,
        policy_engine=YamlPolicyEngine.from_file(POLICY_YAML_PATH),
        ingest_key="test-ingest-key",
        autonomy_mode=autonomy_mode,
    )
    return TestClient(app)


def _event_payload(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "event_id": "9f3c2d84-6a1e-4b22-9f0c-12a8f7c31102",
        "timestamp": "2026-12-07T05:15:10Z",  # Monday
        "hook_phase": "pre_execute",
        "orchestrator": "airflow",
        "dag_id": "risk_hourly_scoring",
        "task_id": "dbt_run_fraud_features",
        "dbt_model": "fraud_features",
        "run_id": "scheduled__2026-12-07T05:00:00Z",
        "try_number": 1,
        "event_type": "VOLUME_SPIKE",
        "environment": "production",
        "source_mode": "live",
        "domain": "fraud",
        "compute": {
            "current_tier": "md-8vcpu",
            "estimated_run_cost_usd": 12.0,
            "avg_duration_sec": 900,
        },
        "telemetry": {
            "row_count": 18400000,
            "baseline_row_count": 4800000,
            "volume_multiplier": 3.83,
        },
        "sla": {
            "deadline_minutes": 45,
            "business_criticality": "critical",
        },
    }
    base.update(overrides)
    return base


def test_events_endpoint_requires_valid_ingest_key(shared_lineage: ManifestLineageResolver) -> None:
    client = _make_client(shared_lineage, _FakeDecisionProvider())
    res = client.post("/api/v1/events", json=_event_payload())
    assert res.status_code == 401


def test_fraud_and_marketing_produce_different_decisions_via_cost_formula(
    shared_lineage: ManifestLineageResolver,
) -> None:
    provider = _FakeDecisionProvider()
    client = _make_client(shared_lineage, provider)

    fraud_res = client.post("/api/v1/events", json=_event_payload(), headers=INGEST_HEADERS)
    assert fraud_res.status_code == 201
    fraud_dec = fraud_res.json()["decision"]
    assert fraud_dec["action"] == "SCALE_UP"
    assert fraud_dec["execution_status"] == "PENDING_APPROVAL"
    assert fraud_dec["directives"]["applied"] is False
    assert fraud_dec["directives"]["target_tier"] == "md-8vcpu"
    assert len(fraud_dec["cost_breakdown"]) == 4

    mkt_payload = _event_payload(
        event_id="1a2b3c4d-6a1e-4b22-9f0c-12a8f7c31199",
        dag_id="marketing_attribution",
        task_id="dbt_run_marketing_weekly",
        dbt_model="marketing_weekly",
        event_type="OVERPROVISIONED_RUN",
        domain="marketing",
        compute={"current_tier": "lg-16vcpu", "estimated_run_cost_usd": 24.0, "avg_duration_sec": 600},
        telemetry={"row_count": 500000, "baseline_row_count": 500000, "volume_multiplier": 1.0},
        sla={"deadline_minutes": 360, "business_criticality": "deferrable"},
    )
    mkt_res = client.post("/api/v1/events", json=mkt_payload, headers=INGEST_HEADERS)
    assert mkt_res.status_code == 201
    mkt_dec = mkt_res.json()["decision"]
    assert mkt_dec["action"] in {"DEFER", "DOWNGRADE"}
    assert mkt_dec["execution_status"] == "AUTO_APPLIED"
    assert mkt_dec["directives"]["applied"] is True
    assert mkt_dec["estimated_cost_delta_usd"] > 0


def test_untagged_stg_orders_inherits_critical_meta_from_manifest(
    shared_lineage: ManifestLineageResolver,
) -> None:
    client = _make_client(shared_lineage, _FakeDecisionProvider())
    payload = _event_payload(
        event_id="22222222-6a1e-4b22-9f0c-12a8f7c31102",
        dag_id="core_staging",
        task_id="dbt_run_stg_orders",
        dbt_model="stg_orders",
        sla={"deadline_minutes": 45, "business_criticality": "low"},
    )

    res = client.post("/api/v1/events", json=payload, headers=INGEST_HEADERS)
    assert res.status_code == 201
    body = res.json()
    assert body["event"]["sla"]["inherited_from"] == "fraud_features"
    assert body["event"]["sla"]["business_criticality"] == "critical"
    assert body["event"]["sla"]["breach_cost_per_hour"] == 5000.0
    assert body["decision"]["action"] == "SCALE_UP"


def test_saturday_non_finance_scale_up_is_overridden_by_yaml_policy(
    shared_lineage: ManifestLineageResolver,
) -> None:
    client = _make_client(shared_lineage, _FakeDecisionProvider())
    payload = _event_payload(
        event_id="33333333-6a1e-4b22-9f0c-12a8f7c31102",
        timestamp="2026-12-05T10:00:00Z",  # Saturday
        domain="fraud",
        sla={"deadline_minutes": 180, "business_criticality": "critical"},
    )

    res = client.post("/api/v1/events", json=payload, headers=INGEST_HEADERS)
    assert res.status_code == 201
    dec = res.json()["decision"]
    assert dec["action"] == "DEFER"
    assert dec["policy_override"]["policy_id"] == "no_weekend_scale_up_non_finance"
    assert dec["policy_version_sha"].startswith("sha256:")


def test_duplicate_idempotency_key_returns_cached_decision_without_second_ai_call(
    shared_lineage: ManifestLineageResolver,
) -> None:
    provider = _FakeDecisionProvider()
    client = _make_client(shared_lineage, provider)
    payload = _event_payload(event_id="44444444-6a1e-4b22-9f0c-12a8f7c31102")

    first = client.post("/api/v1/events", json=payload, headers=INGEST_HEADERS)
    second = client.post("/api/v1/events", json=payload, headers=INGEST_HEADERS)

    assert first.status_code == 201
    assert second.status_code == 200
    assert first.json()["decision"]["decision_id"] == second.json()["decision"]["decision_id"]
    assert len(provider.calls) == 1


def test_provider_timeout_fails_open_to_run_now(shared_lineage: ManifestLineageResolver) -> None:
    provider = _FakeDecisionProvider(fail_with=TimeoutError("exceeded 350ms"))
    client = _make_client(shared_lineage, provider)
    payload = _event_payload(event_id="55555555-6a1e-4b22-9f0c-12a8f7c31102")

    res = client.post("/api/v1/events", json=payload, headers=INGEST_HEADERS)
    assert res.status_code == 201
    dec = res.json()["decision"]
    assert dec["action"] == "RUN_NOW"
    assert dec["directives"]["execute_immediately"] is True
    assert dec["directives"]["target_tier"] == "md-8vcpu"
    assert dec["directives"]["applied"] is False
    assert any("fail_open" in r for r in dec["rationale_factors"])


def test_airflow_webhook_and_lineage_listing_work_end_to_end(
    shared_lineage: ManifestLineageResolver,
) -> None:
    client = _make_client(shared_lineage, _FakeDecisionProvider())
    res = client.post(
        "/api/v1/webhooks/airflow",
        json=_event_payload(event_id="66666666-6a1e-4b22-9f0c-12a8f7c31102"),
        headers=INGEST_HEADERS,
    )
    assert res.status_code == 200
    assert "directives" in res.json()

    listed = client.get("/api/v1/events")
    assert listed.status_code == 200
    assert listed.json()["total"] == 1

    lineage = client.get("/api/v1/lineage/fraud_features")
    assert lineage.status_code == 200
    assert any(e["target_node"] == "fraud_features" for e in lineage.json()["edges"])
