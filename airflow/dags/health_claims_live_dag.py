from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from airflow import DAG
from airflow.operators.python import PythonOperator

from pipeguard_airflow import make_on_failure_callback, make_pre_execute_hook

BROKEN_FCT_CLAIMS_PAYOUT_SQL = """SELECT
    region,
    is_smoker,
    COUNT(*) AS claim_count,
    ROUND(AVG(bmi), 2) AS avg_bmi,
    ROUND(AVG(claim_amount_usd), 2) AS avg_claim_usd,
    ROUND(SUM(claim_amount_usd), 2) AS total_payout_usd
FROM {{ ref('stg_health_claims') }}
GROUP BY 1, 2
"""


def _run_stg_health_claims(**context: Any) -> dict[str, Any]:
    directives = context.get("pipeguard_directives") or {}
    print(f"[PipeGuard] stg_health_claims (1,338 real medical claims) directives: {directives}")
    return directives


def _run_fct_claims_payout_drift(**context: Any) -> None:
    directives = context.get("pipeguard_directives") or {}
    print(f"[PipeGuard] fct_claims_payout pre_execute directives: {directives}")
    raise RuntimeError(
        "dbt.exceptions.DbtDatabaseError: Binder Error: Referenced column "
        "'claim_amount_usd' not found in FROM clause (stg_health_claims)"
    )


with DAG(
    dag_id="health_claims_live_pipeline",
    description="Public US Healthcare Insurance Claims (1,338 rows) — finance-exempt critical lineage + live dbt repair",
    start_date=datetime(2026, 12, 1, tzinfo=timezone.utc),
    schedule=None,
    catchup=False,
    tags=["pipeguard", "healthcare", "finance", "dbt"],
    default_args={
        "owner": "pipeguard",
        "retries": 0,
        "pre_execute": make_pre_execute_hook(),
        "on_failure_callback": make_on_failure_callback(),
    },
) as dag:
    # Untagged staging model -> inherits critical ($6,500/hr, domain=finance) from fct_claims_payout
    stg_claims_task = PythonOperator(
        task_id="dbt_run_stg_health_claims",
        python_callable=_run_stg_health_claims,
        params={
            "dbt_model": "stg_health_claims",
            "domain": "core_etl",
            "current_tier": "md-8vcpu",
            "estimated_run_cost_usd": 14.0,
            "avg_duration_sec": 960,
            "row_count": 6_021,
            "baseline_row_count": 1_338,
            "volume_multiplier": 4.5,
            "deadline_minutes": 40,
            "business_criticality": "low",
            "breach_cost_per_hour": 0.0,
        },
    )

    claims_repair_task = PythonOperator(
        task_id="dbt_run_fct_claims_payout_drift",
        python_callable=_run_fct_claims_payout_drift,
        params={
            "dbt_model": "fct_claims_payout",
            "domain": "finance",
            "current_tier": "md-8vcpu",
            "estimated_run_cost_usd": 11.0,
            "avg_duration_sec": 480,
            "row_count": 1_338,
            "baseline_row_count": 1_338,
            "deadline_minutes": 60,
            "business_criticality": "critical",
            "breach_cost_per_hour": 6500.0,
            "file_path": "models/marts/fct_claims_payout.sql",
            "language": "sql",
            "source_code": BROKEN_FCT_CLAIMS_PAYOUT_SQL,
            "schema_diff": {
                "table_name": "stg_health_claims",
                "removed_columns": ["claim_amount_usd"],
                "added_columns": ["claim_charges_usd"],
                "renamed_columns": {"claim_amount_usd": "claim_charges_usd"},
            },
        },
    )

    stg_claims_task >> claims_repair_task
