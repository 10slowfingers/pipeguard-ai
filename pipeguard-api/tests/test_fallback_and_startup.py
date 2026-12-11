from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from app.main import create_app
from app.providers.fallback import DeterministicFallbackRepairProvider, HeuristicDecisionProvider

REPO_ROOT = Path(__file__).resolve().parents[2]
POLICY_YAML_PATH = REPO_ROOT / "policies" / "pipeguard_policy.yaml"
DBT_PROJECT_DIR = REPO_ROOT / "dbt_project"


def _base_event(
    *,
    dbt_model: str,
    domain: str,
    criticality: str,
    breach_cost: float,
    volume_multiplier: float,
    deadline_minutes: int,
    avg_duration_sec: int = 900,
    hook_phase: str = "pre_execute",
    event_type: str = "VOLUME_SPIKE",
    error_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "timestamp": "2026-12-07T05:15:10Z",
        "hook_phase": hook_phase,
        "orchestrator": "airflow",
        "dag_id": f"dag_{dbt_model}",
        "task_id": f"dbt_run_{dbt_model}",
        "dbt_model": dbt_model,
        "run_id": f"startup-test-{dbt_model}-{hook_phase}",
        "event_type": event_type,
        "domain": domain,
        "compute": {
            "current_tier": "md-8vcpu",
            "estimated_run_cost_usd": 12.0,
            "avg_duration_sec": avg_duration_sec,
        },
        "telemetry": {
            "row_count": int(4_800_000 * volume_multiplier),
            "baseline_row_count": 4_800_000,
            "volume_multiplier": volume_multiplier,
        },
        "sla": {
            "deadline_minutes": deadline_minutes,
            "business_criticality": criticality,
            "breach_cost_per_hour": breach_cost,
        },
        "error_context": error_context,
    }


def test_startup_autoloads_manifest_lineage_and_heuristic_fallback(tmp_path: Path) -> None:
    app = create_app(
        policy_yaml_path=POLICY_YAML_PATH,
        ingest_key="k",
        admin_token="t",
    )
    client = TestClient(app)

    # Untagged stg_orders must automatically inherit critical ($5000/hr) from fraud_features
    res = client.post(
        "/api/v1/events",
        headers={"X-PipeGuard-Key": "k"},
        json=_base_event(
            dbt_model="stg_orders",
            domain="core_etl",
            criticality="low",
            breach_cost=0.0,
            volume_multiplier=3.8,
            deadline_minutes=45,
        ),
    )
    assert res.status_code == 201
    body = res.json()
    assert body["event"]["sla"]["business_criticality"] == "critical"
    assert body["event"]["sla"]["breach_cost_per_hour"] == 5000.0
    assert body["event"]["sla"]["inherited_from"] == "fraud_features"
    assert body["decision"]["action"] == "SCALE_UP"
    assert body["decision"]["output_tokens"] == 0
    assert len(body["decision"]["cost_breakdown"]) == 4

    # Deferrable marketing_weekly with generous deadline must choose DEFER
    mkt = client.post(
        "/api/v1/events",
        headers={"X-PipeGuard-Key": "k"},
        json=_base_event(
            dbt_model="marketing_weekly",
            domain="marketing",
            criticality="deferrable",
            breach_cost=0.0,
            volume_multiplier=1.0,
            deadline_minutes=180,
            avg_duration_sec=600,
            event_type="OVERPROVISIONED_RUN",
        ),
    )
    assert mkt.status_code == 201
    assert mkt.json()["decision"]["action"] == "DEFER"


async def test_heuristic_decision_provider_never_reads_source_code() -> None:
    provider = HeuristicDecisionProvider()
    out = await provider.evaluate_pre_flight(
        {
            "dbt_model": "fraud_features",
            "compute": {"current_tier": "md-8vcpu", "avg_duration_sec": 900},
            "telemetry": {"volume_multiplier": 3.8},
            "sla": {"deadline_minutes": 45, "business_criticality": "critical"},
            "error_context": {"source_code": "SELECT secret FROM private"},
        }
    )
    assert out.provider_name == "heuristic-fallback"
    assert out.output_tokens == 0
    assert out.probs["SCALE_UP"].breach_prob < out.probs["RUN_NOW"].breach_prob


async def test_deterministic_fallback_repair_applies_schema_rename_and_diff() -> None:
    repair = DeterministicFallbackRepairProvider(
        provider_id="openrouter:meta/muse-spark-open",
        model_name="meta/muse-spark-open (offline-fallback)",
        local_only_code=False,
    )
    broken = (
        "SELECT\n"
        "    o.order_date,\n"
        "    o.region_id,\n"
        "    SUM(o.gross_amt_usd) AS total_revenue\n"
        "FROM {{ ref('stg_orders') }} o\n"
        "WHERE o.status = 'COMPLETED'\n"
        "GROUP BY 1, 2\n"
    )
    patch = await repair.generate_patch(
        {
            "dbt_model": "fct_revenue",
            "error_context": {
                "file_path": "models/marts/fct_revenue.sql",
                "language": "sql",
                "source_code": broken,
                "traceback": "Binder Error: Referenced column gross_amt_usd not found",
                "schema_diff": {
                    "table_name": "stg_orders",
                    "renamed_columns": {"gross_amt_usd": "gross_amount_usd"},
                },
            },
        }
    )
    assert "gross_amount_usd" in patch.patched_code
    assert "gross_amt_usd" not in patch.patched_code
    assert "-    SUM(o.gross_amt_usd) AS total_revenue" in patch.unified_diff
    assert "+    SUM(o.gross_amount_usd) AS total_revenue" in patch.unified_diff


def test_placeholder_api_keys_fall_back_to_offline_providers(monkeypatch: Any) -> None:
    from app.config import settings

    monkeypatch.setattr(settings, "gemini_api_key", "your_gemini_api_key_here")
    monkeypatch.setattr(settings, "openrouter_api_key", "your_openrouter_api_key_here")

    app = create_app(policy_yaml_path=POLICY_YAML_PATH, database_url="", ingest_key="k")
    assert isinstance(app.state.decision_provider, HeuristicDecisionProvider)
    assert isinstance(app.state.repair_registry.active, DeterministicFallbackRepairProvider)


def test_settings_do_not_hardcode_model_names_and_load_from_env_file(
    tmp_path: Path, monkeypatch: Any
) -> None:
    from app.config import Settings

    for var in ("DECISION_MODEL", "REPAIR_MODEL", "LOCAL_REPAIR_MODEL"):
        monkeypatch.delenv(var, raising=False)

    empty_cfg = Settings(_env_file=None)
    assert empty_cfg.decision_model == ""
    assert empty_cfg.repair_model == ""
    assert empty_cfg.local_repair_model == ""

    env_file = tmp_path / ".env"
    env_file.write_text(
        "DECISION_MODEL=custom-decision-v1\n"
        "REPAIR_MODEL=custom/repair-model:free\n"
        "LOCAL_REPAIR_MODEL=custom-local-model\n",
        encoding="utf-8",
    )
    loaded = Settings(_env_file=env_file)
    assert loaded.decision_model == "custom-decision-v1"
    assert loaded.repair_model == "custom/repair-model:free"
    assert loaded.local_repair_model == "custom-local-model"


def test_blank_model_names_fall_back_safely_without_crashing(monkeypatch: Any) -> None:
    from app.config import settings

    monkeypatch.setattr(settings, "gemini_api_key", "real-key-123")
    monkeypatch.setattr(settings, "openrouter_api_key", "real-key-456")
    monkeypatch.setattr(settings, "decision_model", "")
    monkeypatch.setattr(settings, "repair_model", "")
    monkeypatch.setattr(settings, "local_repair_model", "")

    app = create_app(policy_yaml_path=POLICY_YAML_PATH, database_url="", ingest_key="k")
    assert isinstance(app.state.decision_provider, HeuristicDecisionProvider)
    assert isinstance(app.state.repair_registry.active, DeterministicFallbackRepairProvider)
