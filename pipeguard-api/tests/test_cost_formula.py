import pytest

from app.services.cost_formula import ActionProbability, CostFormulaInput, evaluate_cost_formula


def test_fraud_critical_volume_spike_selects_scale_up() -> None:
    inp = CostFormulaInput(
        current_tier="md-8vcpu",
        avg_duration_sec=900,
        volume_multiplier=3.83,
        deadline_minutes=45,
        breach_cost_per_hour=5000.0,
        defer_minutes=60,
        probs={
            "RUN_NOW": ActionProbability(breach_prob=0.62, confidence=0.94),
            "DEFER": ActionProbability(breach_prob=0.98, confidence=0.97),
            "DOWNGRADE": ActionProbability(breach_prob=0.89, confidence=0.95),
            "SCALE_UP": ActionProbability(breach_prob=0.04, confidence=0.96),
        },
    )

    result = evaluate_cost_formula(inp)

    assert result.selected_action == "SCALE_UP"
    assert len(result.breakdown) == 4
    by_action = {row.action: row for row in result.breakdown}
    assert by_action["SCALE_UP"].selected is True
    assert by_action["SCALE_UP"].target_tier == "lg-16vcpu"
    assert by_action["SCALE_UP"].total_expected_cost_usd < by_action["RUN_NOW"].total_expected_cost_usd
    assert by_action["DEFER"].compute_usd < by_action["RUN_NOW"].compute_usd
    # Conservative confidence: min(winner=0.96, baseline RUN_NOW=0.94)
    assert result.confidence == pytest.approx(0.94)


def test_marketing_zero_breach_cost_selects_cheapest_compute() -> None:
    inp = CostFormulaInput(
        current_tier="lg-16vcpu",
        avg_duration_sec=600,
        volume_multiplier=1.0,
        deadline_minutes=360,
        breach_cost_per_hour=0.0,
        defer_minutes=120,
        probs={
            "RUN_NOW": ActionProbability(breach_prob=0.02, confidence=0.95),
            "DEFER": ActionProbability(breach_prob=0.05, confidence=0.93),
            "DOWNGRADE": ActionProbability(breach_prob=0.08, confidence=0.91),
            "SCALE_UP": ActionProbability(breach_prob=0.01, confidence=0.96),
        },
    )

    result = evaluate_cost_formula(inp)

    assert result.selected_action in {"DEFER", "DOWNGRADE"}
    by_action = {row.action: row for row in result.breakdown}
    for row in result.breakdown:
        assert row.expected_breach_cost_usd == 0.0
    assert result.estimated_cost_delta_usd > 0.0
    assert by_action[result.selected_action].selected is True


def test_conservative_confidence_takes_minimum_of_winner_and_baseline() -> None:
    inp = CostFormulaInput(
        current_tier="md-8vcpu",
        avg_duration_sec=900,
        volume_multiplier=3.5,
        deadline_minutes=45,
        breach_cost_per_hour=5000.0,
        probs={
            "RUN_NOW": ActionProbability(breach_prob=0.60, confidence=0.71),
            "DEFER": ActionProbability(breach_prob=0.95, confidence=0.92),
            "DOWNGRADE": ActionProbability(breach_prob=0.88, confidence=0.91),
            "SCALE_UP": ActionProbability(breach_prob=0.05, confidence=0.96),
        },
    )

    result = evaluate_cost_formula(inp)
    assert result.selected_action == "SCALE_UP"
    assert result.confidence == pytest.approx(0.71)


def test_expected_delay_hours_is_clamped_within_bounds() -> None:
    inp = CostFormulaInput(
        current_tier="xs-2vcpu",
        avg_duration_sec=60,
        volume_multiplier=1.0,
        deadline_minutes=120,
        breach_cost_per_hour=1000.0,
        defer_minutes=600,  # far beyond deadline
        probs={
            "RUN_NOW": ActionProbability(breach_prob=0.05, confidence=0.9),
            "DEFER": ActionProbability(breach_prob=0.99, confidence=0.9),
            "DOWNGRADE": ActionProbability(breach_prob=0.05, confidence=0.9),
            "SCALE_UP": ActionProbability(breach_prob=0.01, confidence=0.9),
        },
    )

    result = evaluate_cost_formula(inp)
    by_action = {row.action: row for row in result.breakdown}
    assert by_action["RUN_NOW"].expected_delay_hours == 0.25
    assert by_action["DEFER"].expected_delay_hours == 4.0
    assert by_action["DOWNGRADE"].target_tier == "xs-2vcpu"
