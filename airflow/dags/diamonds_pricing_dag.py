from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from airflow import DAG
from airflow.operators.python import PythonOperator

from pipeguard_airflow import make_on_failure_callback, make_pre_execute_hook

UNRESOLVABLE_DIAMOND_SQL = """SELECT
    cut,
    clarity,
    COUNT(*) AS diamond_count,
    ROUND(AVG(wholesale_margin_pct), 2) AS avg_margin_pct,
    ROUND(SUM(price_usd), 2) AS total_valuation_usd
FROM {{ ref('stg_diamonds') }}
GROUP BY 1, 2
"""


def _run_overprovisioned_valuation(**context: Any) -> dict[str, Any]:
    directives = context.get("pipeguard_directives") or {}
    print(f"[PipeGuard] fct_diamond_valuation (53,940 real rows) directives: {directives}")
    return directives


def _run_unresolvable_sql_failure(**context: Any) -> None:
    directives = context.get("pipeguard_directives") or {}
    print(f"[PipeGuard] fct_diamond_valuation_unresolvable directives: {directives}")
    raise RuntimeError(
        "dbt.exceptions.DbtDatabaseError: Binder Error: Referenced column "
        "'wholesale_margin_pct' not found in FROM clause (stg_diamonds)"
    )


with DAG(
    dag_id="diamonds_pricing_pipeline",
    description="Independent public Diamonds dataset (53,940 rows) — FinOps savings + failing dbt build escalation guard",
    start_date=datetime(2026, 12, 1, tzinfo=timezone.utc),
    schedule=None,
    catchup=False,
    tags=["pipeguard", "diamonds", "finops", "dbt"],
    default_args={
        "owner": "pipeguard",
        "retries": 0,
        "pre_execute": make_pre_execute_hook(),
        "on_failure_callback": make_on_failure_callback(),
    },
) as dag:
    overprovisioned_task = PythonOperator(
        task_id="dbt_run_fct_diamond_valuation",
        python_callable=_run_overprovisioned_valuation,
        params={
            "dbt_model": "fct_diamond_valuation",
            "domain": "retail_pricing",
            "current_tier": "xl-32vcpu",
            "estimated_run_cost_usd": 48.0,
            "avg_duration_sec": 900,
            "row_count": 53_940,
            "baseline_row_count": 53_940,
            "deadline_minutes": 240,
            "business_criticality": "deferrable",
            "breach_cost_per_hour": 0.0,
            "event_type": "OVERPROVISIONED_RUN",
        },
    )

    unresolvable_failure_task = PythonOperator(
        task_id="dbt_run_fct_diamond_valuation_unresolvable",
        python_callable=_run_unresolvable_sql_failure,
        params={
            "dbt_model": "fct_diamond_valuation",
            "domain": "retail_pricing",
            "current_tier": "md-8vcpu",
            "estimated_run_cost_usd": 12.0,
            "avg_duration_sec": 600,
            "row_count": 53_940,
            "baseline_row_count": 53_940,
            "deadline_minutes": 180,
            "business_criticality": "deferrable",
            "breach_cost_per_hour": 0.0,
            "file_path": "models/marts/fct_diamond_valuation.sql",
            "language": "sql",
            "source_code": UNRESOLVABLE_DIAMOND_SQL,
            "schema_diff": None,
        },
    )

    overprovisioned_task >> unresolvable_failure_task
