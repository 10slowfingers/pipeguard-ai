from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import pytest

from app.schemas.events import (
    ActionCostBreakdown,
    ComputeSpec,
    DecisionResult,
    DirectivesOut,
    EventDecisionResponse,
    PipelineEvent,
    SlaSpec,
    TelemetrySpec,
)
from app.services.policy_compiler import merge_policy_to_yaml, preview_policy


class _StubCompilerProvider:
    provider_id = "local:muse-glimmer"
    model_name = "muse-glimmer"
    local_only_code = True

    async def compile_policy(self, natural_language_rule: str) -> dict:
        return {
            "id": "no_friday_marketing_scale_up",
            "description": natural_language_rule,
            "when": {
                "days_of_week": ["FRIDAY"],
                "domains": ["marketing"],
                "proposed_action": "SCALE_UP",
            },
            "then": {
                "override_action": "DEFER",
                "reason": "Cuma günleri marketing SCALE_UP engellendi",
            },
        }


def _make_friday_marketing_record() -> EventDecisionResponse:
    ev = PipelineEvent(
        event_id=uuid4(),
        timestamp=datetime(2026, 12, 4, 14, 0, tzinfo=timezone.utc),  # Friday
        hook_phase="pre_execute",
        orchestrator="airflow",
        dag_id="marketing_weekly_dag",
        task_id="dbt_run_marketing_weekly",
        dbt_model="marketing_weekly",
        run_id="run-1",
        event_type="VOLUME_SPIKE",
        domain="marketing",
        compute=ComputeSpec(current_tier="md-8vcpu", estimated_run_cost_usd=12.0, avg_duration_sec=600),
        telemetry=TelemetrySpec(row_count=200000, baseline_row_count=100000, volume_multiplier=2.0),
        sla=SlaSpec(deadline_minutes=240, business_criticality="deferrable"),
    )
    dec = DecisionResult(
        decision_id=uuid4(),
        event_id=ev.event_id,
        decision_provider="gemini-decision-1",
        action="SCALE_UP",
        sla_risk_score=2.0,
        confidence=0.95,
        latency_ms=170.0,
        output_tokens=0,
        autonomy_mode="COPILOT",
        execution_status="PENDING_APPROVAL",
        policy_version_sha="sha256:old",
        cost_breakdown=[
            ActionCostBreakdown(
                action="RUN_NOW", target_tier="md-8vcpu", compute_usd=16.0,
                breach_probability=0.05, expected_delay_hours=0.25,
                expected_breach_cost_usd=0.0, total_expected_cost_usd=16.0, selected=False,
            ),
            ActionCostBreakdown(
                action="DEFER", target_tier="md-8vcpu", compute_usd=9.6,
                breach_probability=0.06, expected_delay_hours=0.25,
                expected_breach_cost_usd=0.0, total_expected_cost_usd=9.6, selected=False,
            ),
            ActionCostBreakdown(
                action="DOWNGRADE", target_tier="sm-4vcpu", compute_usd=13.0,
                breach_probability=0.08, expected_delay_hours=0.25,
                expected_breach_cost_usd=0.0, total_expected_cost_usd=13.0, selected=False,
            ),
            ActionCostBreakdown(
                action="SCALE_UP", target_tier="lg-16vcpu", compute_usd=32.0,
                breach_probability=0.01, expected_delay_hours=0.25,
                expected_breach_cost_usd=0.0, total_expected_cost_usd=32.0, selected=True,
            ),
        ],
        directives=DirectivesOut(applied=False, execute_immediately=True, target_tier="md-8vcpu", defer_seconds=0),
        estimated_cost_delta_usd=-16.0,
        rationale_factors=[],
        created_at=datetime.now(timezone.utc),
    )
    return EventDecisionResponse(event=ev, decision=dec)


async def test_preview_policy_generates_yaml_diff_and_what_if_impact_without_mutating_file(
    tmp_path: Path,
) -> None:
    yaml_path = tmp_path / "pipeguard_policy.yaml"
    original = "version: 1\npolicies: []\n"
    yaml_path.write_text(original, encoding="utf-8")

    preview = await preview_policy(
        natural_language_rule="Cuma günleri marketing için sunucu büyütme",
        repair_provider=_StubCompilerProvider(),
        yaml_path=yaml_path,
        historical_records=[_make_friday_marketing_record()],
    )

    assert "+  - id: no_friday_marketing_scale_up" in preview.yaml_diff
    assert preview.impact.evaluated_events == 1
    assert preview.impact.affected_events == 1
    assert preview.impact.blocked_scale_ups == 1
    assert preview.impact.projected_extra_savings_usd == pytest.approx(22.4)
    # Preview must NOT touch disk
    assert yaml_path.read_text(encoding="utf-8") == original


def test_merge_policy_writes_atomically_and_updates_policy_sha(tmp_path: Path) -> None:
    yaml_path = tmp_path / "pipeguard_policy.yaml"
    yaml_path.write_text("version: 1\npolicies: []\n", encoding="utf-8")

    rule = {
        "id": "no_friday_marketing_scale_up",
        "description": "Cuma günleri marketing için sunucu büyütme",
        "when": {"days_of_week": ["FRIDAY"], "domains": ["marketing"], "proposed_action": "SCALE_UP"},
        "then": {"override_action": "DEFER", "reason": "Cuma kuralı"},
    }
    engine = merge_policy_to_yaml(compiled_rule=rule, yaml_path=yaml_path)

    assert engine.version_sha.startswith("sha256:")
    assert "no_friday_marketing_scale_up" in yaml_path.read_text(encoding="utf-8")

    with pytest.raises(ValueError, match="already exists"):
        merge_policy_to_yaml(compiled_rule=rule, yaml_path=yaml_path)
