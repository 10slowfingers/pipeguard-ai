from __future__ import annotations

import os
import traceback as tb_mod
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from uuid import uuid4

import httpx

_VALID_TIERS = {"xs-2vcpu", "sm-4vcpu", "md-8vcpu", "lg-16vcpu", "xl-32vcpu"}


@dataclass(frozen=True)
class PipeGuardConfig:
    api_url: str = "http://localhost:8000"
    ingest_key: str = ""
    pre_execute_timeout_sec: float = 0.45  # Hard < 450ms fail-open budget
    on_failure_timeout_sec: float = 15.0
    environment: str = "production"
    default_tier: str = "md-8vcpu"

    @classmethod
    def from_env(cls) -> PipeGuardConfig:
        return cls(
            api_url=os.getenv("PIPEGUARD_API_URL", "http://localhost:8000").rstrip("/"),
            ingest_key=os.getenv("PIPEGUARD_INGEST_KEY", ""),
            pre_execute_timeout_sec=float(os.getenv("PIPEGUARD_PRE_EXECUTE_TIMEOUT_SEC", "0.45")),
            on_failure_timeout_sec=float(os.getenv("PIPEGUARD_ON_FAILURE_TIMEOUT_SEC", "15.0")),
            environment=os.getenv("PIPEGUARD_ENVIRONMENT", "production"),
            default_tier=os.getenv("PIPEGUARD_DEFAULT_TIER", "md-8vcpu"),
        )


@dataclass(frozen=True)
class Directives:
    applied: bool
    execute_immediately: bool
    target_tier: str
    defer_seconds: int
    approval_poll_url: str | None = None
    action: str = "RUN_NOW"
    fail_open_reason: str | None = None


def _get(obj: Any, attr: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(attr, default)
    return getattr(obj, attr, default)


def _extract_params(context: dict[str, Any]) -> dict[str, Any]:
    task = context.get("task")
    params = _get(task, "params", None)
    merged: dict[str, Any] = dict(params) if isinstance(params, dict) else {}
    ctx_params = context.get("params")
    if isinstance(ctx_params, dict):
        merged.update(ctx_params)
    return merged


def _classify_failure_type(exc: BaseException | None, schema_diff: dict[str, Any] | None) -> str:
    if schema_diff:
        return "SCHEMA_DRIFT"
    if isinstance(exc, MemoryError):
        return "OOM_ERROR"
    msg = str(exc or "").lower()
    if "column" in msg or "schema" in msg or "binder error" in msg:
        return "SCHEMA_DRIFT"
    if "out of memory" in msg or "oom" in msg:
        return "OOM_ERROR"
    return "SQL_ERROR"


class PipeGuardAirflowClient:
    """Zero-sensor Airflow scheduler hook client (fail-open pre_execute + on_failure_callback)."""

    def __init__(
        self,
        config: PipeGuardConfig | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.config = config or PipeGuardConfig.from_env()
        self._http = http_client

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.config.ingest_key:
            headers["X-PipeGuard-Key"] = self.config.ingest_key
        return headers

    def _webhook_url(self) -> str:
        base = self.config.api_url.rstrip("/")
        if base.endswith("/api/v1/webhooks/airflow") or base.endswith("/api/v1/events"):
            return base
        return f"{base}/api/v1/webhooks/airflow"

    def _base_event(self, context: dict[str, Any], hook_phase: str) -> dict[str, Any]:
        dag = context.get("dag")
        task = context.get("task")
        ti = context.get("ti") or context.get("task_instance")
        params = _extract_params(context)

        dag_id = str(context.get("dag_id") or _get(dag, "dag_id", "unknown_dag"))
        task_id = str(context.get("task_id") or _get(task, "task_id", "unknown_task"))
        run_id = str(context.get("run_id") or _get(ti, "run_id", "manual"))
        try_number = max(1, int(_get(ti, "try_number", context.get("try_number", 1))))

        tier = str(params.get("current_tier", self.config.default_tier))
        if tier not in _VALID_TIERS:
            tier = self.config.default_tier

        row_count = max(0, int(params.get("row_count", 1_000_000)))
        baseline = max(1, int(params.get("baseline_row_count", max(row_count, 1))))
        vol_mult = float(params.get("volume_multiplier", round(row_count / baseline, 2)))

        event_type = str(
            params.get(
                "event_type",
                "VOLUME_SPIKE" if vol_mult >= 2.0 else "TASK_QUEUED",
            )
        )
        ts = context.get("timestamp")
        timestamp = ts if isinstance(ts, str) else datetime.now(timezone.utc).isoformat()

        return {
            "event_id": str(uuid4()),
            "timestamp": timestamp,
            "hook_phase": hook_phase,
            "orchestrator": "airflow",
            "dag_id": dag_id,
            "task_id": task_id,
            "dbt_model": params.get("dbt_model") or context.get("dbt_model"),
            "run_id": run_id,
            "try_number": try_number,
            "idempotency_key": f"{dag_id}:{task_id}:{run_id}:{hook_phase}:{try_number}",
            "event_type": event_type,
            "environment": self.config.environment,
            "source_mode": "live",
            "domain": str(params.get("domain", "core_etl")),
            "compute": {
                "current_tier": tier,
                "estimated_run_cost_usd": float(params.get("estimated_run_cost_usd", 10.0)),
                "avg_duration_sec": max(1, int(params.get("avg_duration_sec", 600))),
            },
            "telemetry": {
                "row_count": row_count,
                "baseline_row_count": baseline,
                "volume_multiplier": vol_mult,
                "queue_delay_sec": max(0, int(params.get("queue_delay_sec", 0))),
            },
            "sla": {
                "deadline_minutes": max(1, int(params.get("deadline_minutes", 60))),
                "sla_clock_utc": params.get("sla_clock_utc"),
                "business_criticality": str(params.get("business_criticality", "low")),
                "breach_cost_per_hour": float(params.get("breach_cost_per_hour", 0.0)),
                "downstream_consumers": list(params.get("downstream_consumers", [])),
            },
            "error_context": None,
        }

    def build_pre_execute_payload(self, context: dict[str, Any]) -> dict[str, Any]:
        # Hard invariant: pre_execute NEVER includes source_code or traceback.
        return self._base_event(context, hook_phase="pre_execute")

    def build_on_failure_payload(self, context: dict[str, Any]) -> dict[str, Any]:
        payload = self._base_event(context, hook_phase="on_failure")
        params = _extract_params(context)
        exc = context.get("exception")
        schema_diff = context.get("schema_diff") or params.get("schema_diff")
        payload["event_type"] = _classify_failure_type(exc, schema_diff)

        if isinstance(exc, BaseException):
            error_class = type(exc).__name__
            formatted_tb = "".join(tb_mod.format_exception(type(exc), exc, exc.__traceback__))
        else:
            error_class = str(context.get("error_class", "TaskFailure"))
            formatted_tb = str(context.get("traceback") or exc or "Task failed")

        file_path = str(context.get("file_path") or params.get("file_path") or "models/unknown.sql")
        language = str(
            context.get("language")
            or params.get("language")
            or ("python" if file_path.endswith(".py") else "sql")
        )
        source_code = context.get("source_code") or params.get("source_code") or ""
        if not source_code and Path(file_path).is_file():
            source_code = Path(file_path).read_text(encoding="utf-8")

        payload["error_context"] = {
            "error_class": error_class,
            "traceback": formatted_tb,
            "file_path": file_path,
            "language": language,
            "source_code": source_code,
            "schema_diff": schema_diff,
        }
        return payload

    def _post(self, payload: dict[str, Any], timeout_sec: float) -> dict[str, Any]:
        url = self._webhook_url()
        headers = self._headers()
        if self._http is not None:
            res = self._http.post(url, json=payload, headers=headers, timeout=timeout_sec)
        else:
            with httpx.Client(timeout=timeout_sec) as client:
                res = client.post(url, json=payload, headers=headers)
        res.raise_for_status()
        return res.json()

    def pre_execute(self, context: dict[str, Any]) -> Directives:
        payload = self.build_pre_execute_payload(context)
        current_tier = payload["compute"]["current_tier"]
        try:
            body = self._post(payload, timeout_sec=self.config.pre_execute_timeout_sec)
            raw_dir = body["directives"]
            directives = Directives(
                applied=bool(raw_dir["applied"]),
                execute_immediately=bool(raw_dir["execute_immediately"]),
                target_tier=str(raw_dir["target_tier"]),
                defer_seconds=int(raw_dir["defer_seconds"]),
                approval_poll_url=raw_dir.get("approval_poll_url"),
                action=str((body.get("decision") or {}).get("action", "RUN_NOW")),
            )
        except Exception as exc:
            # Fail-open guarantee: PipeGuard is never a single point of failure.
            directives = Directives(
                applied=False,
                execute_immediately=True,
                target_tier=current_tier,
                defer_seconds=0,
                action="RUN_NOW",
                fail_open_reason=f"{type(exc).__name__}: {exc}",
            )

        context["pipeguard_directives"] = asdict(directives)
        ti = context.get("ti") or context.get("task_instance")
        xcom_push = getattr(ti, "xcom_push", None)
        if callable(xcom_push):
            xcom_push(key="pipeguard_directives", value=asdict(directives))
        return directives

    def on_failure_callback(self, context: dict[str, Any]) -> dict[str, Any] | None:
        payload = self.build_on_failure_payload(context)
        try:
            return self._post(payload, timeout_sec=self.config.on_failure_timeout_sec)
        except Exception:
            return None


def make_pre_execute_hook(config: PipeGuardConfig | None = None) -> Callable[[dict[str, Any]], Directives]:
    client = PipeGuardAirflowClient(config=config)
    return client.pre_execute


def make_on_failure_callback(
    config: PipeGuardConfig | None = None,
) -> Callable[[dict[str, Any]], dict[str, Any] | None]:
    client = PipeGuardAirflowClient(config=config)
    return client.on_failure_callback
