from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from airflow import DAG
from airflow.operators.python import PythonOperator

from pipeguard_airflow import make_on_failure_callback, make_pre_execute_hook

BROKEN_FCT_CHURN_RISK_SQL = """SELECT
    contract_type,
    payment_method,
    COUNT(*) AS customer_count,
    SUM(is_churned) AS churned_customers,
    ROUND(100.0 * SUM(is_churned) / COUNT(*), 2) AS churn_rate_pct,
    ROUND(SUM(monthly_fee_usd), 2) AS monthly_recurring_revenue_usd
FROM {{ ref('stg_telco_churn') }}
GROUP BY 1, 2
"""


def _run_stg_telco_churn(**context: Any) -> dict[str, Any]:
    directives = context.get("pipeguard_directives") or {}
    print(f"[PipeGuard] stg_telco_churn (7,043 real Telco customers) directives: {directives}")
    return directives


def _run_fct_churn_risk_drift(**context: Any) -> None:
    directives = context.get("pipeguard_directives") or {}
    print(f"[PipeGuard] fct_churn_risk pre_execute directives: {directives}")
    raise RuntimeError(
        "dbt.exceptions.DbtDatabaseError: Binder Error: Referenced column "
        "'monthly_fee_usd' not found in FROM clause (stg_telco_churn)"
    )


with DAG(
    dag_id="telco_churn_live_pipeline",
    description="Public IBM Telco Churn dataset (7,043 customers) — Saturday YAML policy override + live dbt repair",
    start_date=datetime(2026, 12, 1, tzinfo=timezone.utc),
    schedule=None,
    catchup=False,
    tags=["pipeguard", "telco", "churn", "dbt"],
    default_args={
        "owner": "pipeguard",
        "retries": 0,
        "pre_execute": make_pre_execute_hook(),
        "on_failure_callback": make_on_failure_callback(),
    },
) as dag:
    # Untagged staging model + Saturday timestamp -> inherits critical ($4200/hr, retention)
    # and triggers deterministic YAML policy no_weekend_scale_up_non_finance if SCALE_UP is chosen.
    stg_churn_task = PythonOperator(
        task_id="dbt_run_stg_telco_churn",
        python_callable=_run_stg_telco_churn,
        params={
            "dbt_model": "stg_telco_churn",
            "domain": "core_etl",
            "current_tier": "md-8vcpu",
            "estimated_run_cost_usd": 12.0,
            "avg_duration_sec": 900,
            "row_count": 28_172,
            "baseline_row_count": 7_043,
            "volume_multiplier": 4.0,
            "deadline_minutes": 45,
            "business_criticality": "low",
            "breach_cost_per_hour": 0.0,
        },
    )

    churn_repair_task = PythonOperator(
        task_id="dbt_run_fct_churn_risk_drift",
        python_callable=_run_fct_churn_risk_drift,
        params={
            "dbt_model": "fct_churn_risk",
            "domain": "retention",
            "current_tier": "md-8vcpu",
            "estimated_run_cost_usd": 10.5,
            "avg_duration_sec": 540,
            "row_count": 7_043,
            "baseline_row_count": 7_043,
            "deadline_minutes": 60,
            "business_criticality": "critical",
            "breach_cost_per_hour": 4200.0,
            "file_path": "models/marts/fct_churn_risk.sql",
            "language": "sql",
            "source_code": BROKEN_FCT_CHURN_RISK_SQL,
            "schema_diff": {
                "table_name": "stg_telco_churn",
                "removed_columns": ["monthly_fee_usd"],
                "added_columns": ["monthly_charges_usd"],
                "renamed_columns": {"monthly_fee_usd": "monthly_charges_usd"},
            },
        },
    )

    stg_churn_task >> churn_repair_task
