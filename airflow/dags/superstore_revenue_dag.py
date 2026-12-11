from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from airflow import DAG
from airflow.operators.python import PythonOperator

from pipeguard_airflow import make_on_failure_callback, make_pre_execute_hook

BROKEN_REGIONAL_REVENUE_SQL = """SELECT
    region,
    category,
    COUNT(*) AS order_count,
    ROUND(SUM(sales_usd), 2) AS total_sales_usd,
    ROUND(SUM(profit_usd), 2) AS total_profit_usd,
    ROUND(AVG(gross_margin_pct), 2) AS avg_margin_pct
FROM {{ ref('stg_superstore_orders') }}
GROUP BY 1, 2
"""


def _run_stg_superstore_orders(**context: Any) -> dict[str, Any]:
    directives = context.get("pipeguard_directives") or {}
    print(f"[PipeGuard] stg_superstore_orders (9,994 real retail rows) directives: {directives}")
    return directives


def _run_fct_regional_revenue_drift(**context: Any) -> None:
    directives = context.get("pipeguard_directives") or {}
    print(f"[PipeGuard] fct_regional_revenue pre_execute directives: {directives}")
    raise RuntimeError(
        "dbt.exceptions.DbtDatabaseError: Binder Error: Referenced column "
        "'gross_margin_pct' not found in FROM clause (stg_superstore_orders)"
    )


with DAG(
    dag_id="superstore_revenue_pipeline",
    description="Public US Retail Superstore (9,994 rows) — $9,400/hr Relate blast radius + closed-loop episodic memory demo",
    start_date=datetime(2026, 12, 1, tzinfo=timezone.utc),
    schedule=None,
    catchup=False,
    tags=["pipeguard", "relate", "superstore", "finance", "dbt"],
    default_args={
        "owner": "pipeguard",
        "retries": 0,
        "pre_execute": make_pre_execute_hook(),
        "on_failure_callback": make_on_failure_callback(),
    },
) as dag:
    # Untagged staging model -> inherits critical ($7,000/hr) + $9,400/hr Relate blast radius across 2 marts
    stg_superstore_task = PythonOperator(
        task_id="dbt_run_stg_superstore_orders",
        python_callable=_run_stg_superstore_orders,
        params={
            "dbt_model": "stg_superstore_orders",
            "domain": "core_etl",
            "current_tier": "md-8vcpu",
            "estimated_run_cost_usd": 14.0,
            "avg_duration_sec": 960,
            "row_count": 37_977,
            "baseline_row_count": 9_994,
            "volume_multiplier": 3.8,
            "deadline_minutes": 40,
            "business_criticality": "low",
            "breach_cost_per_hour": 0.0,
        },
    )

    # Schema-drift failure with missing gross_margin_pct -> triggers Run 1 (column drop) vs Run 2 (Relate memory recall)
    regional_revenue_repair_task = PythonOperator(
        task_id="dbt_run_fct_regional_revenue_drift",
        python_callable=_run_fct_regional_revenue_drift,
        params={
            "dbt_model": "fct_regional_revenue",
            "domain": "finance",
            "current_tier": "md-8vcpu",
            "estimated_run_cost_usd": 11.0,
            "avg_duration_sec": 420,
            "row_count": 9_994,
            "baseline_row_count": 9_994,
            "deadline_minutes": 60,
            "business_criticality": "critical",
            "breach_cost_per_hour": 7000.0,
            "file_path": "models/marts/fct_regional_revenue.sql",
            "language": "sql",
            "source_code": BROKEN_REGIONAL_REVENUE_SQL,
            "schema_diff": None,
        },
    )

    stg_superstore_task >> regional_revenue_repair_task
