from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from airflow import DAG
from airflow.operators.python import PythonOperator

from pipeguard_airflow import make_on_failure_callback, make_pre_execute_hook

BROKEN_POS_SALES_SQL = """SELECT
    item_name,
    COUNT(*) AS order_lines,
    SUM(quantity) AS total_units_sold,
    ROUND(SUM(order_amount_usd), 2) AS total_sales_usd
FROM {{ ref('stg_pos_orders') }}
GROUP BY 1
"""


def _run_stg_pos(**context: Any) -> dict[str, Any]:
    directives = context.get("pipeguard_directives") or {}
    print(f"[PipeGuard] stg_pos_orders (.tsv, 4,622 rows) directives: {directives}")
    return directives


def _run_pos_sales_drift(**context: Any) -> None:
    directives = context.get("pipeguard_directives") or {}
    print(f"[PipeGuard] fct_pos_menu_sales directives: {directives}")
    raise RuntimeError(
        "dbt.exceptions.DbtDatabaseError: Binder Error: Referenced column "
        "'order_amount_usd' not found in FROM clause (stg_pos_orders)"
    )


with DAG(
    dag_id="tsv_pos_orders_pipeline",
    description="TSV source (pos_orders.tsv, 4,622 restaurant order lines) — FinOps DEFER + live dbt repair",
    start_date=datetime(2026, 12, 1, tzinfo=timezone.utc),
    schedule=None,
    catchup=False,
    tags=["pipeguard", "tsv", "retail_pos", "dbt"],
    default_args={
        "owner": "pipeguard",
        "retries": 0,
        "pre_execute": make_pre_execute_hook(),
        "on_failure_callback": make_on_failure_callback(),
    },
) as dag:
    overprovisioned_stg = PythonOperator(
        task_id="dbt_run_stg_pos_orders_tsv",
        python_callable=_run_stg_pos,
        params={
            "dbt_model": "stg_pos_orders",
            "domain": "retail_pos",
            "current_tier": "lg-16vcpu",
            "estimated_run_cost_usd": 24.0,
            "avg_duration_sec": 720,
            "row_count": 4_622,
            "baseline_row_count": 4_622,
            "deadline_minutes": 240,
            "business_criticality": "deferrable",
            "breach_cost_per_hour": 0.0,
            "event_type": "OVERPROVISIONED_RUN",
        },
    )

    mart_drift_task = PythonOperator(
        task_id="dbt_run_fct_pos_menu_sales_drift",
        python_callable=_run_pos_sales_drift,
        params={
            "dbt_model": "fct_pos_menu_sales",
            "domain": "retail_pos",
            "current_tier": "md-8vcpu",
            "estimated_run_cost_usd": 10.0,
            "avg_duration_sec": 600,
            "row_count": 4_622,
            "baseline_row_count": 4_622,
            "deadline_minutes": 180,
            "business_criticality": "deferrable",
            "breach_cost_per_hour": 0.0,
            "file_path": "models/marts/fct_pos_menu_sales.sql",
            "language": "sql",
            "source_code": BROKEN_POS_SALES_SQL,
            "schema_diff": {
                "table_name": "stg_pos_orders",
                "removed_columns": ["order_amount_usd"],
                "added_columns": ["line_total_usd"],
                "renamed_columns": {"order_amount_usd": "line_total_usd"},
            },
        },
    )

    overprovisioned_stg >> mart_drift_task
