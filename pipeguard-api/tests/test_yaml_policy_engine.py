from datetime import datetime, timezone
from pathlib import Path

from app.services.cost_formula import ActionProbability, CostFormulaInput, evaluate_cost_formula
from app.services.yaml_policy_engine import YamlPolicyEngine

POLICY_PATH = Path(__file__).resolve().parents[2] / "policies" / "pipeguard_policy.yaml"


def _scale_up_result(deadline_minutes: int = 180, defer_minutes: int = 60):
    return evaluate_cost_formula(
        CostFormulaInput(
            current_tier="md-8vcpu",
            avg_duration_sec=600,
            volume_multiplier=2.5,
            deadline_minutes=deadline_minutes,
            breach_cost_per_hour=5000.0,
            defer_minutes=defer_minutes,
            probs={
                "RUN_NOW": ActionProbability(0.55, 0.94),
                "DEFER": ActionProbability(0.80, 0.94),
                "DOWNGRADE": ActionProbability(0.85, 0.94),
                "SCALE_UP": ActionProbability(0.05, 0.95),
            },
        )
    )


def test_saturday_non_finance_scale_up_is_overridden_to_defer_when_within_sla() -> None:
    engine = YamlPolicyEngine.from_file(POLICY_PATH)
    formula = _scale_up_result(deadline_minutes=180, defer_minutes=60)
    saturday = datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)  # Saturday

    outcome = engine.apply(
        formula=formula,
        domain="marketing",
        occurred_at=saturday,
        deadline_minutes=180,
        avg_duration_sec=600,
        volume_multiplier=2.5,
    )

    assert outcome.policy_version_sha.startswith("sha256:")
    assert outcome.final_action == "DEFER"
    assert outcome.policy_override is not None
    assert outcome.policy_override.policy_id == "no_weekend_scale_up_non_finance"
    assert outcome.policy_override.original_action == "SCALE_UP"
    assert outcome.policy_override.enforced_action == "DEFER"


def test_saturday_finance_scale_up_is_exempt_from_weekend_rule() -> None:
    engine = YamlPolicyEngine.from_file(POLICY_PATH)
    formula = _scale_up_result(deadline_minutes=180, defer_minutes=60)
    saturday = datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)

    outcome = engine.apply(
        formula=formula,
        domain="finance",
        occurred_at=saturday,
        deadline_minutes=180,
        avg_duration_sec=600,
        volume_multiplier=2.5,
    )

    assert outcome.final_action == "SCALE_UP"
    assert outcome.policy_override is None


def test_weekday_non_finance_scale_up_is_not_overridden() -> None:
    engine = YamlPolicyEngine.from_file(POLICY_PATH)
    formula = _scale_up_result(deadline_minutes=180, defer_minutes=60)
    monday = datetime(2026, 12, 7, 10, 0, tzinfo=timezone.utc)  # Monday

    outcome = engine.apply(
        formula=formula,
        domain="marketing",
        occurred_at=monday,
        deadline_minutes=180,
        avg_duration_sec=600,
        volume_multiplier=2.5,
    )

    assert outcome.final_action == "SCALE_UP"
    assert outcome.policy_override is None


def test_hard_sla_guard_blocks_defer_that_exceeds_deadline() -> None:
    engine = YamlPolicyEngine.from_file(POLICY_PATH)
    # Tight SLA (45 min) + 60 min defer: DEFER would breach SLA!
    formula = _scale_up_result(deadline_minutes=45, defer_minutes=60)
    saturday = datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)

    outcome = engine.apply(
        formula=formula,
        domain="fraud",
        occurred_at=saturday,
        deadline_minutes=45,
        avg_duration_sec=600,
        volume_multiplier=2.5,
    )

    # Weekend rule blocked SCALE_UP -> tried DEFER -> SLA guard blocked DEFER -> fell back to RUN_NOW
    assert outcome.final_action == "RUN_NOW"
    by_action = {r.action: r for r in outcome.breakdown}
    assert by_action["DEFER"].blocked_by_policy == "sla_deadline_guard"
    assert by_action["SCALE_UP"].blocked_by_policy == "no_weekend_scale_up_non_finance"
    assert by_action["RUN_NOW"].selected is True
