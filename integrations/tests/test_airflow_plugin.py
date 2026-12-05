from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import httpx

from pipeguard_airflow import PipeGuardAirflowClient, PipeGuardConfig


class _FakeTaskInstance:
    def __init__(self, try_number: int = 1) -> None:
        self.try_number = try_number
        self.pushed: dict[str, Any] = {}

    def xcom_push(self, key: str, value: Any) -> None:
        self.pushed[key] = value


def _airflow_context(**extra: Any) -> dict[str, Any]:
    ti = _FakeTaskInstance(try_number=1)
    ctx: dict[str, Any] = {
        "dag": SimpleNamespace(dag_id="risk_hourly_scoring"),
        "task": SimpleNamespace(
            task_id="dbt_run_fraud_features",
            params={
                "dbt_model": "fraud_features",
                "domain": "fraud",
                "current_tier": "md-8vcpu",
                "estimated_run_cost_usd": 12.0,
                "avg_duration_sec": 900,
                "row_count": 18_400_000,
                "baseline_row_count": 4_800_000,
                "deadline_minutes": 45,
                "business_criticality": "critical",
                "breach_cost_per_hour": 5000.0,
                "source_code": "SELECT secret FROM private_table",
            },
        ),
        "run_id": "scheduled__2026-12-07T05:00:00Z",
        "ti": ti,
    }
    ctx.update(extra)
    return ctx


def test_pre_execute_sends_metadata_only_and_applies_directives() -> None:
    captured: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v1/webhooks/airflow"
        assert request.headers["X-PipeGuard-Key"] == "ingest-secret"
        body = json.loads(request.content)
        captured.append(body)
        return httpx.Response(
            200,
            json={
                "decision": {"action": "SCALE_UP"},
                "directives": {
                    "applied": True,
                    "execute_immediately": True,
                    "target_tier": "lg-16vcpu",
                    "defer_seconds": 0,
                    "approval_poll_url": None,
                },
            },
        )

    client = PipeGuardAirflowClient(
        config=PipeGuardConfig(api_url="http://pipeguard.local", ingest_key="ingest-secret"),
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    ctx = _airflow_context()
    directives = client.pre_execute(ctx)

    assert len(captured) == 1
    payload = captured[0]
    assert payload["hook_phase"] == "pre_execute"
    assert payload["orchestrator"] == "airflow"
    assert payload["error_context"] is None
    assert "SELECT secret" not in json.dumps(payload)
    assert payload["idempotency_key"] == (
        "risk_hourly_scoring:dbt_run_fraud_features:scheduled__2026-12-07T05:00:00Z:pre_execute:1"
    )
    assert directives.applied is True
    assert directives.target_tier == "lg-16vcpu"
    assert directives.action == "SCALE_UP"
    assert ctx["ti"].pushed["pipeguard_directives"]["target_tier"] == "lg-16vcpu"


def test_pre_execute_fails_open_on_timeout_and_http_error() -> None:
    def timeout_handler(_: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("exceeded 450ms budget")

    timeout_client = PipeGuardAirflowClient(
        config=PipeGuardConfig(api_url="http://pipeguard.local", pre_execute_timeout_sec=0.45),
        http_client=httpx.Client(transport=httpx.MockTransport(timeout_handler)),
    )
    d1 = timeout_client.pre_execute(_airflow_context())
    assert d1.applied is False
    assert d1.execute_immediately is True
    assert d1.target_tier == "md-8vcpu"
    assert d1.defer_seconds == 0
    assert d1.action == "RUN_NOW"
    assert d1.fail_open_reason is not None

    def error_handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="service unavailable")

    error_client = PipeGuardAirflowClient(
        config=PipeGuardConfig(api_url="http://pipeguard.local"),
        http_client=httpx.Client(transport=httpx.MockTransport(error_handler)),
    )
    d2 = error_client.pre_execute(_airflow_context())
    assert d2.applied is False
    assert d2.execute_immediately is True
    assert d2.target_tier == "md-8vcpu"


def test_on_failure_callback_sends_error_context_and_never_raises_on_network_error() -> None:
    captured: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "decision": {"action": "REPAIR_CODE"},
                "directives": {
                    "applied": False,
                    "execute_immediately": False,
                    "target_tier": "md-8vcpu",
                    "defer_seconds": 0,
                },
            },
        )

    client = PipeGuardAirflowClient(
        config=PipeGuardConfig(api_url="http://pipeguard.local", ingest_key="k"),
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    ctx = _airflow_context(
        exception=RuntimeError("Binder Error: column gross_amt_usd not found"),
        file_path="models/marts/fct_revenue.sql",
        language="sql",
        source_code="SELECT gross_amt_usd FROM stg_orders",
        schema_diff={
            "table_name": "stg_orders",
            "renamed_columns": {"gross_amt_usd": "gross_amount_usd"},
        },
    )
    result = client.on_failure_callback(ctx)
    assert result is not None
    assert len(captured) == 1
    assert captured[0]["hook_phase"] == "on_failure"
    assert captured[0]["event_type"] == "SCHEMA_DRIFT"
    assert captured[0]["error_context"]["file_path"] == "models/marts/fct_revenue.sql"
    assert captured[0]["error_context"]["schema_diff"]["renamed_columns"] == {
        "gross_amt_usd": "gross_amount_usd"
    }

    # Network failure during on_failure_callback must be swallowed cleanly
    def broken_handler(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    broken_client = PipeGuardAirflowClient(
        config=PipeGuardConfig(api_url="http://pipeguard.local"),
        http_client=httpx.Client(transport=httpx.MockTransport(broken_handler)),
    )
    assert broken_client.on_failure_callback(ctx) is None
