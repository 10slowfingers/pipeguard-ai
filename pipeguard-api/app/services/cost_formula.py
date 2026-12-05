from __future__ import annotations

from dataclasses import dataclass

TIER_ORDER: tuple[str, ...] = (
    "xs-2vcpu",
    "sm-4vcpu",
    "md-8vcpu",
    "lg-16vcpu",
    "xl-32vcpu",
)

# Transparent compute tier pricing (USD/hour) and relative speed factor (md-8vcpu = 1.0)
TIER_PRICE_PER_HOUR: dict[str, float] = {
    "xs-2vcpu": 12.0,
    "sm-4vcpu": 24.0,
    "md-8vcpu": 48.0,
    "lg-16vcpu": 96.0,
    "xl-32vcpu": 192.0,
}

TIER_SPEED_FACTOR: dict[str, float] = {
    "xs-2vcpu": 0.35,
    "sm-4vcpu": 0.60,
    "md-8vcpu": 1.00,
    "lg-16vcpu": 1.80,
    "xl-32vcpu": 3.00,
}

DEFER_OFFPEAK_DISCOUNT: float = 0.60  # 40% cheaper off-peak / spot window
MIN_DELAY_HOURS: float = 0.25
MAX_DELAY_HOURS: float = 4.0

PRE_FLIGHT_ACTIONS: tuple[str, ...] = ("RUN_NOW", "DEFER", "DOWNGRADE", "SCALE_UP")


@dataclass(frozen=True)
class ActionProbability:
    breach_prob: float
    confidence: float


@dataclass(frozen=True)
class CostFormulaInput:
    current_tier: str
    avg_duration_sec: int
    volume_multiplier: float
    deadline_minutes: int
    breach_cost_per_hour: float
    probs: dict[str, ActionProbability]
    defer_minutes: int = 60


@dataclass(frozen=True)
class ActionCostRow:
    action: str
    target_tier: str
    compute_usd: float
    breach_probability: float
    expected_delay_hours: float
    expected_breach_cost_usd: float
    total_expected_cost_usd: float
    selected: bool = False
    blocked_by_policy: str | None = None


@dataclass(frozen=True)
class CostFormulaResult:
    selected_action: str
    target_tier: str
    defer_minutes: int | None
    confidence: float
    estimated_cost_delta_usd: float
    breakdown: list[ActionCostRow]


def _step_tier(current_tier: str, delta: int) -> str:
    idx = TIER_ORDER.index(current_tier) if current_tier in TIER_ORDER else 2
    return TIER_ORDER[max(0, min(len(TIER_ORDER) - 1, idx + delta))]


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def evaluate_cost_formula(inp: CostFormulaInput) -> CostFormulaResult:
    """Computes cost(a) = compute(a) + P(breach|a) * expected_delay_hours(a) * breach_cost_per_hour."""
    base_speed = TIER_SPEED_FACTOR.get(inp.current_tier, 1.0)
    deadline_sec = inp.deadline_minutes * 60
    raw_rows: list[ActionCostRow] = []

    for action in PRE_FLIGHT_ACTIONS:
        if action == "DOWNGRADE":
            target_tier = _step_tier(inp.current_tier, -1)
            defer_sec = 0
            price_mult = 1.0
        elif action == "SCALE_UP":
            target_tier = _step_tier(inp.current_tier, +1)
            defer_sec = 0
            price_mult = 1.0
        elif action == "DEFER":
            target_tier = inp.current_tier
            defer_sec = inp.defer_minutes * 60
            price_mult = DEFER_OFFPEAK_DISCOUNT
        else:  # RUN_NOW
            target_tier = inp.current_tier
            defer_sec = 0
            price_mult = 1.0

        relative_speed = TIER_SPEED_FACTOR[target_tier] / base_speed
        est_duration_sec = (inp.avg_duration_sec * max(inp.volume_multiplier, 0.1)) / relative_speed
        compute_usd = round((est_duration_sec / 3600.0) * TIER_PRICE_PER_HOUR[target_tier] * price_mult, 2)

        overflow_hours = (est_duration_sec + defer_sec - deadline_sec) / 3600.0
        expected_delay_hours = round(_clamp(overflow_hours, MIN_DELAY_HOURS, MAX_DELAY_HOURS), 2)

        prob = inp.probs.get(action, ActionProbability(breach_prob=0.5, confidence=0.0))
        expected_breach_cost = round(prob.breach_prob * expected_delay_hours * inp.breach_cost_per_hour, 2)
        total_cost = round(compute_usd + expected_breach_cost, 2)

        raw_rows.append(
            ActionCostRow(
                action=action,
                target_tier=target_tier,
                compute_usd=compute_usd,
                breach_probability=round(prob.breach_prob, 4),
                expected_delay_hours=expected_delay_hours,
                expected_breach_cost_usd=expected_breach_cost,
                total_expected_cost_usd=total_cost,
            )
        )

    winner = min(raw_rows, key=lambda r: r.total_expected_cost_usd)
    run_now_row = next(r for r in raw_rows if r.action == "RUN_NOW")

    breakdown = [
        ActionCostRow(**{**r.__dict__, "selected": r.action == winner.action})
        for r in raw_rows
    ]

    winner_conf = inp.probs.get(winner.action, ActionProbability(0.5, 0.0)).confidence
    baseline_conf = inp.probs.get("RUN_NOW", ActionProbability(0.5, 0.0)).confidence
    conservative_conf = round(min(winner_conf, baseline_conf), 4)

    # Positive delta = compute savings vs RUN_NOW; negative delta = extra compute spend
    cost_delta = round(run_now_row.compute_usd - winner.compute_usd, 2)

    return CostFormulaResult(
        selected_action=winner.action,
        target_tier=winner.target_tier,
        defer_minutes=inp.defer_minutes if winner.action == "DEFER" else None,
        confidence=conservative_conf,
        estimated_cost_delta_usd=cost_delta,
        breakdown=breakdown,
    )
