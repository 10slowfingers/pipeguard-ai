from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from airflow import DAG
from airflow.operators.python import PythonOperator

from pipeguard_airflow import make_on_failure_callback, make_pre_execute_hook

BROKEN_BOX_OFFICE_SQL = """SELECT
    genre,
    COUNT(*) AS movie_count,
    ROUND(SUM(COALESCE(production_budget_usd, 0.0)), 2) AS total_budget_usd,
    ROUND(SUM(global_gross_usd), 2) AS total_worldwide_gross_usd,
    ROUND(AVG(imdb_rating), 2) AS avg_imdb_rating
FROM {{ ref('stg_box_office_movies') }}
GROUP BY 1
"""


def _run_stg_movies(**context: Any) -> dict[str, Any]:
    directives = context.get("pipeguard_directives") or {}
    print(f"[PipeGuard] stg_box_office_movies (.json, 3,201 rows) directives: {directives}")
    return directives


def _run_box_office_drift(**context: Any) -> None:
    directives = context.get("pipeguard_directives") or {}
    print(f"[PipeGuard] fct_box_office_roi directives: {directives}")
    raise RuntimeError(
        "dbt.exceptions.DbtDatabaseError: Binder Error: Referenced column "
        "'global_gross_usd' not found in FROM clause (stg_box_office_movies)"
    )


with DAG(
    dag_id="json_box_office_pipeline",
    description="JSON source (box_office_movies.json, 3,201 movies) — media lineage + live dbt repair",
    start_date=datetime(2026, 12, 1, tzinfo=timezone.utc),
    schedule=None,
    catchup=False,
    tags=["pipeguard", "json", "media", "dbt"],
    default_args={
        "owner": "pipeguard",
        "retries": 0,
        "pre_execute": make_pre_execute_hook(),
        "on_failure_callback": make_on_failure_callback(),
    },
) as dag:
    stg_task = PythonOperator(
        task_id="dbt_run_stg_box_office_movies_json",
        python_callable=_run_stg_movies,
        params={
            "dbt_model": "stg_box_office_movies",
            "domain": "core_etl",
            "current_tier": "md-8vcpu",
            "estimated_run_cost_usd": 11.0,
            "avg_duration_sec": 840,
            "row_count": 12_804,
            "baseline_row_count": 3_201,
            "volume_multiplier": 4.0,
            "deadline_minutes": 45,
            "business_criticality": "low",
            "breach_cost_per_hour": 0.0,
        },
    )

    mart_drift_task = PythonOperator(
        task_id="dbt_run_fct_box_office_roi_drift",
        python_callable=_run_box_office_drift,
        params={
            "dbt_model": "fct_box_office_roi",
            "domain": "media",
            "current_tier": "md-8vcpu",
            "estimated_run_cost_usd": 9.5,
            "avg_duration_sec": 500,
            "row_count": 3_201,
            "baseline_row_count": 3_201,
            "deadline_minutes": 90,
            "business_criticality": "high",
            "breach_cost_per_hour": 1800.0,
            "file_path": "models/marts/fct_box_office_roi.sql",
            "language": "sql",
            "source_code": BROKEN_BOX_OFFICE_SQL,
            "schema_diff": {
                "table_name": "stg_box_office_movies",
                "removed_columns": ["global_gross_usd"],
                "added_columns": ["worldwide_gross_usd"],
                "renamed_columns": {"global_gross_usd": "worldwide_gross_usd"},
            },
        },
    )

    stg_task >> mart_drift_task
