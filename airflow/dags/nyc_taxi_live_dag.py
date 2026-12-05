from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from airflow import DAG
from airflow.operators.python import PythonOperator

from pipeguard_airflow import make_on_failure_callback, make_pre_execute_hook

BROKEN_FCT_TAXI_REVENUE_SQL = """SELECT
    pickup_borough,
    color,
    COUNT(*) AS trip_count,
    ROUND(SUM(fare_usd), 2) AS total_fare_usd,
    ROUND(SUM(tip), 2) AS total_tip_usd,
    ROUND(SUM(total), 2) AS total_revenue_usd
FROM {{ ref('stg_nyc_taxis') }}
GROUP BY 1, 2
"""


def _run_stg_nyc_taxis(**context: Any) -> dict[str, Any]:
    directives = context.get("pipeguard_directives") or {}
    print(f"[PipeGuard] stg_nyc_taxis (6,433 real NYC taxi rows) directives: {directives}")
    return directives


def _run_fct_taxi_revenue_drift(**context: Any) -> None:
    directives = context.get("pipeguard_directives") or {}
    print(f"[PipeGuard] fct_taxi_revenue pre_execute directives: {directives}")
    raise RuntimeError(
        "dbt.exceptions.DbtDatabaseError: Binder Error: Referenced column "
        "'fare_usd' not found in FROM clause (stg_nyc_taxis)"
    )


with DAG(
    dag_id="nyc_taxi_live_pipeline",
    description="Independent public NYC Taxis dataset (6,433 real trips) — lineage inheritance + live Muse Ember dbt repair",
    start_date=datetime(2026, 12, 1, tzinfo=timezone.utc),
    schedule=None,
    catchup=False,
    tags=["pipeguard", "nyc-taxis", "dbt", "live"],
    default_args={
        "owner": "pipeguard",
        "retries": 0,
        "pre_execute": make_pre_execute_hook(),
        "on_failure_callback": make_on_failure_callback(),
    },
) as dag:
    # Intentionally sent with low/0 SLA so PipeGuard inherits critical ($3,200/hr) from fct_taxi_revenue via manifest.json
    stg_taxis_task = PythonOperator(
        task_id="dbt_run_stg_nyc_taxis",
        python_callable=_run_stg_nyc_taxis,
        params={
            "dbt_model": "stg_nyc_taxis",
            "domain": "core_etl",
            "current_tier": "md-8vcpu",
            "estimated_run_cost_usd": 9.5,
            "avg_duration_sec": 780,
            "row_count": 25_732,
            "baseline_row_count": 6_433,
            "volume_multiplier": 4.0,
            "deadline_minutes": 40,
            "business_criticality": "low",
            "breach_cost_per_hour": 0.0,
        },
    )

    taxi_revenue_repair_task = PythonOperator(
        task_id="dbt_run_fct_taxi_revenue_drift",
        python_callable=_run_fct_taxi_revenue_drift,
        params={
            "dbt_model": "fct_taxi_revenue",
            "domain": "mobility",
            "current_tier": "md-8vcpu",
            "estimated_run_cost_usd": 11.0,
            "avg_duration_sec": 540,
            "row_count": 6_433,
            "baseline_row_count": 6_433,
            "deadline_minutes": 60,
            "business_criticality": "critical",
            "breach_cost_per_hour": 3200.0,
            "file_path": "models/marts/fct_taxi_revenue.sql",
            "language": "sql",
            "source_code": BROKEN_FCT_TAXI_REVENUE_SQL,
            "schema_diff": {
                "table_name": "stg_nyc_taxis",
                "removed_columns": ["fare_usd"],
                "added_columns": ["fare"],
                "renamed_columns": {"fare_usd": "fare"},
            },
        },
    )

    stg_taxis_task >> taxi_revenue_repair_task
