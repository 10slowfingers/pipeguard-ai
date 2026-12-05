from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from airflow import DAG
from airflow.operators.python import PythonOperator

from pipeguard_airflow import make_on_failure_callback, make_pre_execute_hook

BROKEN_FCT_REVENUE_SQL = """SELECT
    o.order_date,
    o.region_id,
    SUM(o.gross_amt_usd) AS total_revenue
FROM {{ ref('stg_orders') }} o
WHERE o.status = 'COMPLETED'
GROUP BY 1, 2
"""


def _run_pre_flight_task(**context: Any) -> dict[str, Any]:
    directives = context.get("pipeguard_directives") or {}
    task_id = context["task"].task_id
    print(f"[PipeGuard] {task_id} received directives: {directives}")
    return directives


def _run_failing_revenue_model(**context: Any) -> None:
    directives = context.get("pipeguard_directives") or {}
    print(f"[PipeGuard] fct_revenue pre_execute directives: {directives}")
    raise RuntimeError(
        "dbt.exceptions.DbtDatabaseError: Binder Error: Referenced column "
        "'gross_amt_usd' not found in FROM clause (stg_orders)"
    )


with DAG(
    dag_id="pipeguard_live_demo",
    description="Live PipeGuard AI pre_execute (FinOps) and on_failure (dbt self-healing) walkthrough",
    start_date=datetime(2026, 12, 1, tzinfo=timezone.utc),
    schedule=None,
    catchup=False,
    tags=["pipeguard", "finops", "dbt"],
    default_args={
        "owner": "pipeguard",
        "retries": 0,
        "pre_execute": make_pre_execute_hook(),
        "on_failure_callback": make_on_failure_callback(),
    },
) as dag:
    fraud_task = PythonOperator(
        task_id="dbt_run_fraud_features",
        python_callable=_run_pre_flight_task,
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
        },
    )

    marketing_task = PythonOperator(
        task_id="dbt_run_marketing_weekly",
        python_callable=_run_pre_flight_task,
        params={
            "dbt_model": "marketing_weekly",
            "domain": "marketing",
            "current_tier": "md-8vcpu",
            "estimated_run_cost_usd": 14.0,
            "avg_duration_sec": 600,
            "row_count": 1_200_000,
            "baseline_row_count": 1_150_000,
            "deadline_minutes": 180,
            "business_criticality": "deferrable",
            "breach_cost_per_hour": 0.0,
            "event_type": "OVERPROVISIONED_RUN",
        },
    )

    revenue_repair_task = PythonOperator(
        task_id="dbt_run_fct_revenue_schema_drift",
        python_callable=_run_failing_revenue_model,
        params={
            "dbt_model": "fct_revenue",
            "domain": "finance",
            "current_tier": "md-8vcpu",
            "estimated_run_cost_usd": 10.0,
            "avg_duration_sec": 480,
            "row_count": 4_820,
            "baseline_row_count": 4_820,
            "deadline_minutes": 60,
            "business_criticality": "critical",
            "breach_cost_per_hour": 2500.0,
            "file_path": "models/marts/fct_revenue.sql",
            "language": "sql",
            "source_code": BROKEN_FCT_REVENUE_SQL,
            "schema_diff": {
                "table_name": "stg_orders",
                "removed_columns": ["gross_amt_usd"],
                "added_columns": ["gross_amount_usd"],
                "renamed_columns": {"gross_amt_usd": "gross_amount_usd"},
            },
        },
    )

    fraud_task >> marketing_task >> revenue_repair_task
