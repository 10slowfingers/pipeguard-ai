from __future__ import annotations

from pathlib import Path

import pytest

from app.services.dbt_sandbox import DbtSandboxVerifier

DBT_PROJECT_DIR = Path(__file__).resolve().parents[2] / "dbt_project"


async def test_valid_dbt_sql_patch_passes_sandbox_and_leaves_repo_untouched(
    tmp_path: Path,
) -> None:
    original_sql = (DBT_PROJECT_DIR / "models/marts/fct_revenue.sql").read_text(encoding="utf-8")
    verifier = DbtSandboxVerifier(
        dbt_project_dir=DBT_PROJECT_DIR,
        sandbox_root=tmp_path,
        max_concurrent_runs=2,
    )

    patched_sql = (
        "SELECT\n"
        "    o.order_date,\n"
        "    o.region_id,\n"
        "    SUM(o.gross_amount_usd) AS total_revenue\n"
        "FROM {{ ref('stg_orders') }} o\n"
        "WHERE o.status = 'COMPLETED'\n"
        "GROUP BY 1, 2\n"
    )

    outcome = await verifier.verify(
        patch_id="patch-pass-01",
        file_path="models/marts/fct_revenue.sql",
        language="sql",
        patched_code=patched_sql,
        dbt_model="fct_revenue",
    )

    assert outcome.safety_checks.syntax_valid is True
    assert outcome.safety_checks.non_destructive is True
    assert outcome.safety_checks.eligible_for_pr is True
    assert outcome.verification.engine == "dbt-duckdb"
    assert outcome.verification.passed is True
    assert outcome.verification.dbt_models_passed >= 1
    assert outcome.verification.dbt_tests_passed >= 2
    assert outcome.verification.row_count_after > 0
    assert outcome.verification.row_count_after == outcome.verification.row_count_before
    assert outcome.verification.row_diff_pct == 0.0
    assert outcome.verification.output_columns == ["order_date", "region_id", "total_revenue"]
    # Repo is immutable and disposable sandbox directory is cleaned up
    assert (DBT_PROJECT_DIR / "models/marts/fct_revenue.sql").read_text(encoding="utf-8") == original_sql
    assert not (tmp_path / "patch-pass-01").exists()


async def test_failing_dbt_test_blocks_pr_eligibility_and_escalates(tmp_path: Path) -> None:
    verifier = DbtSandboxVerifier(
        dbt_project_dir=DBT_PROJECT_DIR,
        sandbox_root=tmp_path,
        max_concurrent_runs=2,
    )

    # Produces NULL total_revenue -> fails dbt not_null_fct_revenue_total_revenue test
    buggy_sql = (
        "SELECT\n"
        "    o.order_date,\n"
        "    o.region_id,\n"
        "    CAST(NULL AS DOUBLE) AS total_revenue\n"
        "FROM {{ ref('stg_orders') }} o\n"
        "GROUP BY 1, 2\n"
    )

    outcome = await verifier.verify(
        patch_id="patch-fail-02",
        file_path="models/marts/fct_revenue.sql",
        language="sql",
        patched_code=buggy_sql,
        dbt_model="fct_revenue",
    )

    assert outcome.verification.passed is False
    assert outcome.safety_checks.eligible_for_pr is False
    assert outcome.verification.error_message is not None
    assert not (tmp_path / "patch-fail-02").exists()


async def test_destructive_sql_is_rejected_before_running_dbt(tmp_path: Path) -> None:
    verifier = DbtSandboxVerifier(
        dbt_project_dir=DBT_PROJECT_DIR,
        sandbox_root=tmp_path,
    )

    outcome = await verifier.verify(
        patch_id="patch-drop-03",
        file_path="models/marts/fct_revenue.sql",
        language="sql",
        patched_code="DROP TABLE stg_orders; SELECT 1;",
        dbt_model="fct_revenue",
    )

    assert outcome.safety_checks.non_destructive is False
    assert outcome.safety_checks.eligible_for_pr is False
    assert outcome.verification.passed is False


async def test_path_traversal_file_path_is_rejected(tmp_path: Path) -> None:
    verifier = DbtSandboxVerifier(
        dbt_project_dir=DBT_PROJECT_DIR,
        sandbox_root=tmp_path,
    )

    with pytest.raises(ValueError, match="outside sandbox"):
        await verifier.verify(
            patch_id="patch-escape-04",
            file_path="../../outside.sql",
            language="sql",
            patched_code="SELECT 1",
            dbt_model="fct_revenue",
        )


async def test_python_patch_verifies_ast_syntax_in_isolated_subprocess(tmp_path: Path) -> None:
    verifier = DbtSandboxVerifier(
        dbt_project_dir=DBT_PROJECT_DIR,
        sandbox_root=tmp_path,
    )

    ok = await verifier.verify(
        patch_id="patch-py-ok",
        file_path="dags/etl_orders.py",
        language="python",
        patched_code="def run_batch(rows: list[int]) -> int:\n    return sum(rows)\n",
        dbt_model=None,
    )
    assert ok.safety_checks.syntax_valid is True
    assert ok.safety_checks.eligible_for_pr is True
    assert ok.verification.engine == "python-subprocess"
    assert ok.verification.passed is True

    bad = await verifier.verify(
        patch_id="patch-py-bad",
        file_path="dags/etl_orders.py",
        language="python",
        patched_code="def broken(:\n    pass\n",
        dbt_model=None,
    )
    assert bad.safety_checks.syntax_valid is False
    assert bad.safety_checks.eligible_for_pr is False
    assert bad.verification.passed is False


async def test_dropped_output_column_emits_schema_warning(tmp_path: Path) -> None:
    verifier = DbtSandboxVerifier(
        dbt_project_dir=DBT_PROJECT_DIR,
        sandbox_root=tmp_path,
        max_concurrent_runs=2,
    )

    # Drops region_id while keeping order_date & total_revenue (dbt tests still pass)
    dropped_col_sql = (
        "SELECT\n"
        "    o.order_date,\n"
        "    SUM(o.gross_amount_usd) AS total_revenue\n"
        "FROM {{ ref('stg_orders') }} o\n"
        "WHERE o.status = 'COMPLETED'\n"
        "GROUP BY 1\n"
    )

    outcome = await verifier.verify(
        patch_id="patch-drop-col-05",
        file_path="models/marts/fct_revenue.sql",
        language="sql",
        patched_code=dropped_col_sql,
        dbt_model="fct_revenue",
    )

    assert outcome.verification.passed is True
    assert outcome.verification.output_columns == ["order_date", "total_revenue"]
    assert any("region_id" in w for w in outcome.safety_checks.warnings)
