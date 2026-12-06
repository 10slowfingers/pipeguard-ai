from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from airflow import DAG
from airflow.operators.python import PythonOperator

from pipeguard_airflow import make_on_failure_callback, make_pre_execute_hook

BROKEN_PAYROLL_SQL = """SELECT
    country,
    COUNT(*) AS employee_count,
    ROUND(AVG(salary_usd), 2) AS avg_salary_usd,
    ROUND(SUM(salary_usd), 2) AS total_payroll_usd
FROM {{ ref('stg_hr_employees') }}
GROUP BY 1
"""


def _run_stg_hr(**context: Any) -> dict[str, Any]:
    directives = context.get("pipeguard_directives") or {}
    print(f"[PipeGuard] stg_hr_employees (.parquet, 1,000 rows) directives: {directives}")
    return directives


def _run_payroll_drift(**context: Any) -> None:
    directives = context.get("pipeguard_directives") or {}
    print(f"[PipeGuard] fct_payroll_by_country directives: {directives}")
    raise RuntimeError(
        "dbt.exceptions.DbtDatabaseError: Binder Error: Referenced column "
        "'salary_usd' not found in FROM clause (stg_hr_employees)"
    )


with DAG(
    dag_id="parquet_payroll_pipeline",
    description="Apache Parquet source (hr_employees.parquet, 1,000 rows) — critical finance lineage + dbt repair",
    start_date=datetime(2026, 12, 1, tzinfo=timezone.utc),
    schedule=None,
    catchup=False,
    tags=["pipeguard", "parquet", "finance", "dbt"],
    default_args={
        "owner": "pipeguard",
        "retries": 0,
        "pre_execute": make_pre_execute_hook(),
        "on_failure_callback": make_on_failure_callback(),
    },
) as dag:
    stg_task = PythonOperator(
        task_id="dbt_run_stg_hr_employees_parquet",
        python_callable=_run_stg_hr,
        params={
            "dbt_model": "stg_hr_employees",
            "domain": "core_etl",
            "current_tier": "md-8vcpu",
            "estimated_run_cost_usd": 13.0,
            "avg_duration_sec": 920,
            "row_count": 4_200,
            "baseline_row_count": 1_000,
            "volume_multiplier": 4.2,
            "deadline_minutes": 40,
            "business_criticality": "low",
            "breach_cost_per_hour": 0.0,
        },
    )

    mart_drift_task = PythonOperator(
        task_id="dbt_run_fct_payroll_by_country_drift",
        python_callable=_run_payroll_drift,
        params={
            "dbt_model": "fct_payroll_by_country",
            "domain": "finance",
            "current_tier": "md-8vcpu",
            "estimated_run_cost_usd": 10.0,
            "avg_duration_sec": 480,
            "row_count": 1_000,
            "baseline_row_count": 1_000,
            "deadline_minutes": 60,
            "business_criticality": "critical",
            "breach_cost_per_hour": 5500.0,
            "file_path": "models/marts/fct_payroll_by_country.sql",
            "language": "sql",
            "source_code": BROKEN_PAYROLL_SQL,
            "schema_diff": {
                "table_name": "stg_hr_employees",
                "removed_columns": ["salary_usd"],
                "added_columns": ["annual_salary_usd"],
                "renamed_columns": {"salary_usd": "annual_salary_usd"},
            },
        },
    )

    stg_task >> mart_drift_task
