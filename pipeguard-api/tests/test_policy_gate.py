from app.services.policy_gate import evaluate_policy_gate


def test_shadow_mode_always_simulates_with_noop_directives() -> None:
    gate = evaluate_policy_gate(
        decision_id="dec-1",
        autonomy_mode="SHADOW",
        proposed_action="SCALE_UP",
        current_tier="md-8vcpu",
        target_tier="lg-16vcpu",
        defer_minutes=None,
        sla_risk_score=9.0,
        confidence=0.98,
        confidence_threshold=0.85,
    )

    assert gate.action == "SCALE_UP"
    assert gate.execution_status == "SIMULATED"
    assert gate.directives.applied is False
    assert gate.directives.execute_immediately is True
    assert gate.directives.target_tier == "md-8vcpu"
    assert gate.directives.defer_seconds == 0


def test_low_confidence_escalates_to_ask_human_even_in_autopilot() -> None:
    gate = evaluate_policy_gate(
        decision_id="dec-2",
        autonomy_mode="AUTOPILOT",
        proposed_action="DEFER",
        current_tier="lg-16vcpu",
        target_tier="lg-16vcpu",
        defer_minutes=60,
        sla_risk_score=2.5,
        confidence=0.72,
        confidence_threshold=0.85,
    )

    assert gate.action == "ASK_HUMAN"
    assert gate.execution_status == "PENDING_APPROVAL"
    assert gate.directives.applied is False
    assert gate.directives.execute_immediately is False
    assert gate.directives.defer_seconds == 300
    assert gate.directives.approval_poll_url == "/api/v1/decisions/dec-2"


def test_copilot_auto_applies_low_risk_defer_and_downgrade() -> None:
    gate = evaluate_policy_gate(
        decision_id="dec-3",
        autonomy_mode="COPILOT",
        proposed_action="DEFER",
        current_tier="lg-16vcpu",
        target_tier="lg-16vcpu",
        defer_minutes=90,
        sla_risk_score=1.8,
        confidence=0.95,
        confidence_threshold=0.85,
    )

    assert gate.action == "DEFER"
    assert gate.execution_status == "AUTO_APPLIED"
    assert gate.directives.applied is True
    assert gate.directives.execute_immediately is False
    assert gate.directives.defer_seconds == 5400


def test_copilot_scale_up_critical_uses_fail_safe_current_tier_directives() -> None:
    gate = evaluate_policy_gate(
        decision_id="dec-4",
        autonomy_mode="COPILOT",
        proposed_action="SCALE_UP",
        current_tier="md-8vcpu",
        target_tier="lg-16vcpu",
        defer_minutes=None,
        sla_risk_score=8.9,
        confidence=0.94,
        confidence_threshold=0.85,
    )

    assert gate.action == "SCALE_UP"
    assert gate.execution_status == "PENDING_APPROVAL"
    # Never apply lg-16vcpu before approval, and never block a critical SLA task
    assert gate.directives.applied is False
    assert gate.directives.execute_immediately is True
    assert gate.directives.target_tier == "md-8vcpu"
    assert gate.directives.approval_poll_url is None


def test_autopilot_auto_applies_high_confidence_scale_up() -> None:
    gate = evaluate_policy_gate(
        decision_id="dec-5",
        autonomy_mode="AUTOPILOT",
        proposed_action="SCALE_UP",
        current_tier="md-8vcpu",
        target_tier="lg-16vcpu",
        defer_minutes=None,
        sla_risk_score=8.9,
        confidence=0.94,
        confidence_threshold=0.85,
    )

    assert gate.action == "SCALE_UP"
    assert gate.execution_status == "AUTO_APPLIED"
    assert gate.directives.applied is True
    assert gate.directives.execute_immediately is True
    assert gate.directives.target_tier == "lg-16vcpu"
