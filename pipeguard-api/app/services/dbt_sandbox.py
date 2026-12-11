from __future__ import annotations

import ast
import asyncio
import json
import os
import re
import shutil
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import duckdb

DESTRUCTIVE_SQL_RE = re.compile(
    r"\b(DROP\s+(TABLE|VIEW|SCHEMA|DATABASE)|TRUNCATE\b|ALTER\s+TABLE\s+\S+\s+DROP\b)",
    re.IGNORECASE,
)
UNCONDITIONAL_DELETE_RE = re.compile(r"\bDELETE\s+FROM\b(?![\s\S]*\bWHERE\b)", re.IGNORECASE)


@dataclass(frozen=True)
class SafetyChecks:
    syntax_valid: bool
    non_destructive: bool
    eligible_for_pr: bool
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class SandboxVerification:
    engine: str
    command: str
    passed: bool
    execution_ms: float
    dbt_models_passed: int = 0
    dbt_tests_passed: int = 0
    row_count_before: int = 0
    row_count_after: int = 0
    row_diff_pct: float = 0.0
    output_columns: list[str] = field(default_factory=list)
    stdout_summary: str = ""
    error_message: str | None = None


@dataclass(frozen=True)
class SandboxOutcome:
    safety_checks: SafetyChecks
    verification: SandboxVerification


def _safe_target_path(base_dir: Path, relative_path: str) -> Path:
    resolved_base = base_dir.resolve()
    candidate = (resolved_base / relative_path).resolve()
    if not candidate.is_relative_to(resolved_base):
        raise ValueError(f"Patch path resolves outside sandbox: {relative_path}")
    return candidate


def _static_check(language: str, code: str) -> tuple[bool, bool, list[str]]:
    warnings: list[str] = []
    if not code.strip():
        return False, True, ["Patched code is empty"]

    if language == "sql":
        if DESTRUCTIVE_SQL_RE.search(code) or UNCONDITIONAL_DELETE_RE.search(code):
            warnings.append("Destructive SQL DDL/DML detected (DROP/TRUNCATE/unconditional DELETE)")
            return True, False, warnings
        return True, True, warnings

    # Python AST syntax check
    try:
        ast.parse(code)
    except SyntaxError as exc:
        warnings.append(f"Python SyntaxError at line {exc.lineno}: {exc.msg}")
        return False, True, warnings
    return True, True, warnings


def _read_duckdb_table_stats(db_path: Path, model_name: str) -> tuple[int, list[str]]:
    if not db_path.exists():
        return 0, []
    conn = duckdb.connect(str(db_path), read_only=True)
    try:
        cols_rows = conn.execute(f'DESCRIBE "{model_name}"').fetchall()
        columns = [str(r[0]) for r in cols_rows]
        count = int(conn.execute(f'SELECT COUNT(*) FROM "{model_name}"').fetchone()[0])
        return count, columns
    except Exception:
        return 0, []
    finally:
        conn.close()


def _parse_run_results(target_dir: Path) -> tuple[int, int, list[str]]:
    results_path = target_dir / "run_results.json"
    if not results_path.exists():
        return 0, 0, []
    data = json.loads(results_path.read_text(encoding="utf-8"))
    models_passed = 0
    tests_passed = 0
    failures: list[str] = []
    for item in data.get("results", []):
        uid = str(item.get("unique_id", ""))
        status = str(item.get("status", ""))
        if status in {"success", "pass"}:
            if uid.startswith("model."):
                models_passed += 1
            elif uid.startswith("test."):
                tests_passed += 1
        elif status in {"error", "fail"}:
            msg = item.get("message") or status
            failures.append(f"{uid}: {msg}")
    return models_passed, tests_passed, failures


class DbtSandboxVerifier:
    """Runs real isolated `dbt build --select <model>+` + DuckDB row diff without mutating the repo."""

    def __init__(
        self,
        dbt_project_dir: Path,
        sandbox_root: Path = Path("/tmp/pipeguard-sandbox"),
        max_concurrent_runs: int = 2,
        timeout_sec: float = 60.0,
    ) -> None:
        self._dbt_project_dir = dbt_project_dir
        self._sandbox_root = sandbox_root
        self._semaphore = asyncio.Semaphore(max_concurrent_runs)
        self._timeout_sec = timeout_sec

    async def _run_dbt_build(self, project_dir: Path, db_path: Path, select: str) -> tuple[int, str, str]:
        dbt_bin = str(Path(sys.executable).parent / "dbt")
        target_dir = project_dir / "target"
        log_dir = project_dir / "logs"
        env = {
            **os.environ,
            "DBT_SEND_ANONYMOUS_USAGE_STATS": "false",
            "DUCKDB_PATH": str(db_path),
        }
        proc = await asyncio.create_subprocess_exec(
            dbt_bin,
            "build",
            "--select",
            select,
            "--project-dir",
            str(project_dir),
            "--profiles-dir",
            str(project_dir),
            "--target-path",
            str(target_dir),
            "--log-path",
            str(log_dir),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=env,
        )
        stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=self._timeout_sec)
        return proc.returncode or 0, stdout_b.decode("utf-8", errors="replace"), stderr_b.decode("utf-8", errors="replace")

    async def _verify_python_subprocess(self, work_dir: Path, target_file: Path) -> tuple[bool, float, str | None]:
        t0 = time.perf_counter()
        proc = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "py_compile",
            str(target_file),
            cwd=str(work_dir),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        _, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=5.0)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        if proc.returncode != 0:
            return False, elapsed_ms, stderr_b.decode("utf-8", errors="replace").strip()
        return True, elapsed_ms, None

    async def verify(
        self,
        patch_id: str,
        file_path: str,
        language: str,
        patched_code: str,
        dbt_model: str | None = None,
        locale: str = "en",
    ) -> SandboxOutcome:
        safe_id = re.sub(r"[^a-zA-Z0-9_-]", "_", patch_id)
        work_dir = self._sandbox_root / safe_id
        project_copy = work_dir / "project"
        # Validate relative path traversal BEFORE creating any files
        _safe_target_path(project_copy, file_path)

        syntax_valid, non_destructive, warnings = _static_check(language, patched_code)
        if not syntax_valid or not non_destructive:
            return SandboxOutcome(
                safety_checks=SafetyChecks(
                    syntax_valid=syntax_valid,
                    non_destructive=non_destructive,
                    eligible_for_pr=False,
                    warnings=warnings,
                ),
                verification=SandboxVerification(
                    engine="dbt-duckdb" if language == "sql" else "python-subprocess",
                    command=f"dbt build --select {dbt_model}+" if dbt_model else "python -m py_compile",
                    passed=False,
                    execution_ms=0.0,
                    error_message="; ".join(warnings),
                ),
            )

        async with self._semaphore:
            try:
                work_dir.mkdir(parents=True, exist_ok=True)
                if language == "python":
                    target_file = _safe_target_path(project_copy, file_path)
                    target_file.parent.mkdir(parents=True, exist_ok=True)
                    target_file.write_text(patched_code, encoding="utf-8")
                    passed, elapsed_ms, err = await self._verify_python_subprocess(work_dir, target_file)
                    return SandboxOutcome(
                        safety_checks=SafetyChecks(
                            syntax_valid=passed,
                            non_destructive=True,
                            eligible_for_pr=passed,
                            warnings=warnings,
                        ),
                        verification=SandboxVerification(
                            engine="python-subprocess",
                            command=f"python -m py_compile {file_path}",
                            passed=passed,
                            execution_ms=elapsed_ms,
                            stdout_summary="Isolated Python syntax and compile check passed." if passed else "",
                            error_message=err,
                        ),
                    )

                # SQL / dbt path: copy read-only repo into disposable sandbox
                shutil.copytree(
                    self._dbt_project_dir,
                    project_copy,
                    ignore=shutil.ignore_patterns("target", "logs", ".user.yml", "*.duckdb*"),
                )
                model = dbt_model or Path(file_path).stem
                baseline_db = work_dir / "baseline.duckdb"
                patched_db = work_dir / "patched.duckdb"

                # 1. Baseline build to measure pre-patch row count & output schema
                base_rc, _, _ = await self._run_dbt_build(project_copy, baseline_db, f"+{model}")
                if base_rc == 0:
                    row_before, baseline_cols = _read_duckdb_table_stats(baseline_db, model)
                else:
                    row_before, baseline_cols = 0, []

                # 2. Apply patch strictly inside disposable sandbox copy
                target_file = _safe_target_path(project_copy, file_path)
                target_file.parent.mkdir(parents=True, exist_ok=True)
                target_file.write_text(patched_code, encoding="utf-8")

                # 3. Run real dbt build on patched model + upstream seeds + downstream dependents
                command_label = f"dbt build --select {model}+"
                t0 = time.perf_counter()
                rc, _, stderr = await self._run_dbt_build(project_copy, patched_db, f"+{model}+")
                elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

                models_ok, tests_ok, failures = _parse_run_results(project_copy / "target")
                row_after, output_cols = _read_duckdb_table_stats(patched_db, model)

                if row_before > 0:
                    row_diff_pct = round(((row_after - row_before) / row_before) * 100.0, 2)
                else:
                    row_before = row_after
                    row_diff_pct = 0.0

                passed = rc == 0 and not failures
                if passed and baseline_cols and output_cols:
                    dropped_cols = [c for c in baseline_cols if c not in output_cols]
                    if dropped_cols:
                        cols_text = ", ".join(dropped_cols)
                        warnings.append(
                            f"Çıktı kolonu eksildi ({cols_text}) — downstream etkiyi doğrulayın"
                            if locale == "tr"
                            else f"Output column(s) dropped ({cols_text}) — verify downstream impact"
                        )
                error_msg = "; ".join(failures) if failures else (stderr.strip() if rc != 0 else None)
                summary = (
                    f"Completed successfully: {models_ok} models, {tests_ok} tests passed, 0 errors. "
                    f"Row diff {row_diff_pct}%."
                    if passed
                    else ""
                )
                return SandboxOutcome(
                    safety_checks=SafetyChecks(
                        syntax_valid=passed,
                        non_destructive=True,
                        eligible_for_pr=passed,
                        warnings=warnings,
                    ),
                    verification=SandboxVerification(
                        engine="dbt-duckdb",
                        command=command_label,
                        passed=passed,
                        execution_ms=elapsed_ms,
                        dbt_models_passed=models_ok,
                        dbt_tests_passed=tests_ok,
                        row_count_before=row_before,
                        row_count_after=row_after,
                        row_diff_pct=row_diff_pct,
                        output_columns=output_cols,
                        stdout_summary=summary,
                        error_message=error_msg,
                    ),
                )
            finally:
                shutil.rmtree(work_dir, ignore_errors=True)
