from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

BROKEN_FCT_REVENUE_RENAME_SQL = """SELECT
    o.order_date,
    o.region_id,
    SUM(o.gross_amt_usd) AS total_revenue
FROM {{ ref('stg_orders') }} o
WHERE o.status = 'COMPLETED'
GROUP BY 1, 2
"""

BROKEN_FCT_REVENUE_UNRESOLVABLE_SQL = """SELECT
    o.order_date,
    o.region_id,
    SUM(o.nonexistent_legacy_metric) AS total_revenue
FROM {{ ref('stg_orders') }} o
WHERE o.status = 'COMPLETED'
GROUP BY 1, 2
"""


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _idem(dag_id: str, task_id: str, run_id: str, hook_phase: str) -> str:
    return f"{dag_id}:{task_id}:{run_id}:{hook_phase}:1"


def fraud_volume_spike(seq: int = 1) -> dict[str, Any]:
    dag_id = "risk_hourly_scoring"
    task_id = "dbt_run_fraud_features"
    run_id = f"demo_fraud_{seq}_{uuid4().hex[:6]}"
    return {
        "event_id": str(uuid4()),
        "timestamp": "2026-12-07T05:15:10Z",  # Monday
        "hook_phase": "pre_execute",
        "orchestrator": "airflow",
        "dag_id": dag_id,
        "task_id": task_id,
        "dbt_model": "fraud_features",
        "run_id": run_id,
        "try_number": 1,
        "idempotency_key": _idem(dag_id, task_id, run_id, "pre_execute"),
        "event_type": "VOLUME_SPIKE",
        "environment": "production",
        "source_mode": "demo",
        "domain": "fraud",
        "compute": {
            "current_tier": "md-8vcpu",
            "estimated_run_cost_usd": 12.0,
            "avg_duration_sec": 900,
            "cpu_utilization_pct": 88.5,
            "memory_utilization_pct": 79.2,
        },
        "telemetry": {
            "row_count": 18_400_000,
            "baseline_row_count": 4_800_000,
            "volume_multiplier": 3.83,
            "queue_delay_sec": 35,
        },
        "sla": {
            "deadline_minutes": 45,
            "sla_clock_utc": "06:00",
            "business_criticality": "critical",
            "breach_cost_per_hour": 5000.0,
            "downstream_consumers": ["realtime_fraud_api", "risk_ops_dashboard"],
        },
        "error_context": None,
    }


def marketing_overprovisioned(seq: int = 1) -> dict[str, Any]:
    dag_id = "growth_weekly_attribution"
    task_id = "dbt_run_marketing_weekly"
    run_id = f"demo_marketing_{seq}_{uuid4().hex[:6]}"
    return {
        "event_id": str(uuid4()),
        "timestamp": "2026-12-07T09:15:00Z",  # Monday
        "hook_phase": "pre_execute",
        "orchestrator": "airflow",
        "dag_id": dag_id,
        "task_id": task_id,
        "dbt_model": "marketing_weekly",
        "run_id": run_id,
        "try_number": 1,
        "idempotency_key": _idem(dag_id, task_id, run_id, "pre_execute"),
        "event_type": "OVERPROVISIONED_RUN",
        "environment": "production",
        "source_mode": "demo",
        "domain": "marketing",
        "compute": {
            "current_tier": "md-8vcpu",
            "estimated_run_cost_usd": 14.0,
            "avg_duration_sec": 600,
            "cpu_utilization_pct": 21.0,
            "memory_utilization_pct": 18.4,
        },
        "telemetry": {
            "row_count": 1_200_000,
            "baseline_row_count": 1_150_000,
            "volume_multiplier": 1.04,
            "queue_delay_sec": 5,
        },
        "sla": {
            "deadline_minutes": 180,
            "sla_clock_utc": None,
            "business_criticality": "deferrable",
            "breach_cost_per_hour": 0.0,
            "downstream_consumers": ["marketing_bi_rollup"],
        },
        "error_context": None,
    }


def untagged_stg_orders_spike(seq: int = 1) -> dict[str, Any]:
    dag_id = "core_orders_ingestion"
    task_id = "dbt_run_stg_orders"
    run_id = f"demo_stg_orders_{seq}_{uuid4().hex[:6]}"
    return {
        "event_id": str(uuid4()),
        "timestamp": "2026-12-07T05:05:00Z",  # Monday
        "hook_phase": "pre_execute",
        "orchestrator": "airflow",
        "dag_id": dag_id,
        "task_id": task_id,
        "dbt_model": "stg_orders",
        "run_id": run_id,
        "try_number": 1,
        "idempotency_key": _idem(dag_id, task_id, run_id, "pre_execute"),
        "event_type": "VOLUME_SPIKE",
        "environment": "production",
        "source_mode": "demo",
        "domain": "core_etl",
        "compute": {
            "current_tier": "md-8vcpu",
            "estimated_run_cost_usd": 12.0,
            "avg_duration_sec": 900,
        },
        "telemetry": {
            "row_count": 17_500_000,
            "baseline_row_count": 4_600_000,
            "volume_multiplier": 3.8,
            "queue_delay_sec": 20,
        },
        "sla": {
            "deadline_minutes": 45,
            "business_criticality": "low",
            "breach_cost_per_hour": 0.0,
        },
        "error_context": None,
    }


def saturday_non_finance_spike(seq: int = 1) -> dict[str, Any]:
    dag_id = "growth_campaign_scoring"
    task_id = "spark_score_campaign_cohorts"
    run_id = f"demo_saturday_policy_{seq}_{uuid4().hex[:6]}"
    return {
        "event_id": str(uuid4()),
        "timestamp": "2026-12-05T10:15:00Z",  # Saturday -> triggers no_weekend_scale_up_non_finance
        "hook_phase": "pre_execute",
        "orchestrator": "airflow",
        "dag_id": dag_id,
        "task_id": task_id,
        "dbt_model": None,
        "run_id": run_id,
        "try_number": 1,
        "idempotency_key": _idem(dag_id, task_id, run_id, "pre_execute"),
        "event_type": "VOLUME_SPIKE",
        "environment": "production",
        "source_mode": "demo",
        "domain": "marketing",
        "compute": {
            "current_tier": "md-8vcpu",
            "estimated_run_cost_usd": 12.0,
            "avg_duration_sec": 900,
        },
        "telemetry": {
            "row_count": 15_000_000,
            "baseline_row_count": 4_200_000,
            "volume_multiplier": 3.57,
            "queue_delay_sec": 40,
        },
        "sla": {
            "deadline_minutes": 45,
            "business_criticality": "high",
            "breach_cost_per_hour": 2000.0,
            "downstream_consumers": ["campaign_targeting_feed"],
        },
        "error_context": None,
    }


def fct_revenue_passing_repair(seq: int = 1) -> dict[str, Any]:
    dag_id = "finance_daily_revenue"
    task_id = "dbt_run_fct_revenue"
    run_id = f"demo_repair_pass_{seq}_{uuid4().hex[:6]}"
    return {
        "event_id": str(uuid4()),
        "timestamp": _now_iso(),
        "hook_phase": "on_failure",
        "orchestrator": "airflow",
        "dag_id": dag_id,
        "task_id": task_id,
        "dbt_model": "fct_revenue",
        "run_id": run_id,
        "try_number": 1,
        "idempotency_key": _idem(dag_id, task_id, run_id, "on_failure"),
        "event_type": "SCHEMA_DRIFT",
        "environment": "production",
        "source_mode": "demo",
        "domain": "finance",
        "compute": {
            "current_tier": "md-8vcpu",
            "estimated_run_cost_usd": 10.0,
            "avg_duration_sec": 480,
        },
        "telemetry": {
            "row_count": 4_820,
            "baseline_row_count": 4_820,
            "volume_multiplier": 1.0,
        },
        "sla": {
            "deadline_minutes": 60,
            "sla_clock_utc": "07:00",
            "business_criticality": "critical",
            "breach_cost_per_hour": 2500.0,
            "downstream_consumers": ["cfo_daily_revenue_board"],
        },
        "error_context": {
            "error_class": "BinderException",
            "traceback": (
                "dbt.exceptions.DbtDatabaseError: Binder Error: Referenced column "
                "'gross_amt_usd' not found in FROM clause (stg_orders)"
            ),
            "file_path": "models/marts/fct_revenue.sql",
            "language": "sql",
            "source_code": BROKEN_FCT_REVENUE_RENAME_SQL,
            "schema_diff": {
                "table_name": "stg_orders",
                "removed_columns": ["gross_amt_usd"],
                "added_columns": ["gross_amount_usd"],
                "renamed_columns": {"gross_amt_usd": "gross_amount_usd"},
            },
        },
    }


def fct_revenue_failing_repair(seq: int = 1) -> dict[str, Any]:
    dag_id = "finance_daily_revenue"
    task_id = "dbt_run_fct_revenue_legacy"
    run_id = f"demo_repair_fail_{seq}_{uuid4().hex[:6]}"
    return {
        "event_id": str(uuid4()),
        "timestamp": _now_iso(),
        "hook_phase": "on_failure",
        "orchestrator": "airflow",
        "dag_id": dag_id,
        "task_id": task_id,
        "dbt_model": "fct_revenue",
        "run_id": run_id,
        "try_number": 1,
        "idempotency_key": _idem(dag_id, task_id, run_id, "on_failure"),
        "event_type": "SQL_ERROR",
        "environment": "production",
        "source_mode": "demo",
        "domain": "finance",
        "compute": {
            "current_tier": "md-8vcpu",
            "estimated_run_cost_usd": 10.0,
            "avg_duration_sec": 480,
        },
        "telemetry": {
            "row_count": 4_820,
            "baseline_row_count": 4_820,
            "volume_multiplier": 1.0,
        },
        "sla": {
            "deadline_minutes": 60,
            "sla_clock_utc": "07:00",
            "business_criticality": "critical",
            "breach_cost_per_hour": 2500.0,
            "downstream_consumers": ["cfo_daily_revenue_board"],
        },
        "error_context": {
            "error_class": "BinderException",
            "traceback": (
                "dbt.exceptions.DbtDatabaseError: Binder Error: Referenced column "
                "'nonexistent_legacy_metric' not found in FROM clause"
            ),
            "file_path": "models/marts/fct_revenue.sql",
            "language": "sql",
            "source_code": BROKEN_FCT_REVENUE_UNRESOLVABLE_SQL,
            "schema_diff": None,
        },
    }


def routine_task_queued(seq: int = 1) -> dict[str, Any]:
    dag_id = "core_inventory_sync"
    task_id = "dbt_run_inventory_snapshot"
    run_id = f"demo_routine_{seq}_{uuid4().hex[:6]}"
    return {
        "event_id": str(uuid4()),
        "timestamp": "2026-12-07T11:30:00Z",
        "hook_phase": "pre_execute",
        "orchestrator": "airflow",
        "dag_id": dag_id,
        "task_id": task_id,
        "dbt_model": None,
        "run_id": run_id,
        "try_number": 1,
        "idempotency_key": _idem(dag_id, task_id, run_id, "pre_execute"),
        "event_type": "TASK_QUEUED",
        "environment": "production",
        "source_mode": "demo",
        "domain": "core_etl",
        "compute": {
            "current_tier": "sm-4vcpu",
            "estimated_run_cost_usd": 4.0,
            "avg_duration_sec": 300,
        },
        "telemetry": {
            "row_count": 900_000,
            "baseline_row_count": 880_000,
            "volume_multiplier": 1.02,
            "queue_delay_sec": 0,
        },
        "sla": {
            "deadline_minutes": 120,
            "business_criticality": "low",
            "breach_cost_per_hour": 0.0,
        },
        "error_context": None,
    }


def build_demo_showcase_batch(seq: int = 1) -> list[dict[str, Any]]:
    """Returns the 6 core PipeGuard showcase scenes in narrative order."""
    return [
        fraud_volume_spike(seq),
        marketing_overprovisioned(seq),
        untagged_stg_orders_spike(seq),
        saturday_non_finance_spike(seq),
        fct_revenue_passing_repair(seq),
        fct_revenue_failing_repair(seq),
    ]


def iter_demo_stream(repair_ratio: float = 0.05) -> Iterator[dict[str, Any]]:
    """Yields the 6 showcase events first, then steady traffic matching repair_ratio."""
    for event in build_demo_showcase_batch(seq=1):
        yield event

    repair_every = max(2, round(1.0 / max(repair_ratio, 0.01)))
    pre_flight_builders = (
        marketing_overprovisioned,
        fraud_volume_spike,
        routine_task_queued,
        untagged_stg_orders_spike,
        saturday_non_finance_spike,
    )
    repair_builders = (fct_revenue_passing_repair, fct_revenue_failing_repair)

    step = 1
    repair_idx = 0
    while True:
        if step % repair_every == 0:
            yield repair_builders[repair_idx % len(repair_builders)](seq=step + 1)
            repair_idx += 1
        else:
            yield pre_flight_builders[step % len(pre_flight_builders)](seq=step + 1)
        step += 1
