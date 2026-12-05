from __future__ import annotations

from dataclasses import dataclass

CRITICAL_SLA_RISK = 7.5
COPILOT_AUTO_RISK_CEILING = 4.0
HITL_RESCHEDULE_SECONDS = 300


@dataclass(frozen=True)
class ExecutionDirectives:
    applied: bool
    execute_immediately: bool
    target_tier: str
    defer_seconds: int
    approval_poll_url: str | None = None


@dataclass(frozen=True)
class GateResult:
    action: str
    execution_status: str
    directives: ExecutionDirectives


def _pending_directives(decision_id: str, current_tier: str, sla_risk_score: float) -> ExecutionDirectives:
    if sla_risk_score >= CRITICAL_SLA_RISK:
        # Fail-safe: never delay a critical SLA task waiting for a human click
        return ExecutionDirectives(
            applied=False,
            execute_immediately=True,
            target_tier=current_tier,
            defer_seconds=0,
            approval_poll_url=None,
        )
    return ExecutionDirectives(
        applied=False,
        execute_immediately=False,
        target_tier=current_tier,
        defer_seconds=HITL_RESCHEDULE_SECONDS,
        approval_poll_url=f"/api/v1/decisions/{decision_id}",
    )


def _applied_directives(action: str, target_tier: str, defer_minutes: int | None) -> ExecutionDirectives:
    if action == "DEFER":
        return ExecutionDirectives(
            applied=True,
            execute_immediately=False,
            target_tier=target_tier,
            defer_seconds=(defer_minutes or 60) * 60,
        )
    return ExecutionDirectives(
        applied=True,
        execute_immediately=True,
        target_tier=target_tier,
        defer_seconds=0,
    )


def evaluate_policy_gate(
    decision_id: str,
    autonomy_mode: str,
    proposed_action: str,
    current_tier: str,
    target_tier: str,
    defer_minutes: int | None,
    sla_risk_score: float,
    confidence: float,
    confidence_threshold: float = 0.85,
) -> GateResult:
    mode = autonomy_mode.upper()

    if mode == "SHADOW":
        return GateResult(
            action=proposed_action,
            execution_status="SIMULATED",
            directives=ExecutionDirectives(
                applied=False,
                execute_immediately=True,
                target_tier=current_tier,
                defer_seconds=0,
            ),
        )

    if confidence < confidence_threshold:
        return GateResult(
            action="ASK_HUMAN",
            execution_status="PENDING_APPROVAL",
            directives=_pending_directives(decision_id, current_tier, sla_risk_score),
        )

    if mode == "AUTOPILOT":
        if proposed_action == "REPAIR_CODE":
            # Never auto-merge code patches; repair pipeline opens verified PR only
            return GateResult(
                action="REPAIR_CODE",
                execution_status="AUTO_APPLIED",
                directives=ExecutionDirectives(
                    applied=False,
                    execute_immediately=False,
                    target_tier=current_tier,
                    defer_seconds=0,
                ),
            )
        return GateResult(
            action=proposed_action,
            execution_status="AUTO_APPLIED",
            directives=_applied_directives(proposed_action, target_tier, defer_minutes),
        )

    # COPILOT mode (default)
    if proposed_action == "RUN_NOW":
        return GateResult(
            action="RUN_NOW",
            execution_status="AUTO_APPLIED",
            directives=_applied_directives("RUN_NOW", current_tier, None),
        )
    if proposed_action in {"DEFER", "DOWNGRADE"} and sla_risk_score < COPILOT_AUTO_RISK_CEILING:
        return GateResult(
            action=proposed_action,
            execution_status="AUTO_APPLIED",
            directives=_applied_directives(proposed_action, target_tier, defer_minutes),
        )
    return GateResult(
        action=proposed_action,
        execution_status="PENDING_APPROVAL",
        directives=_pending_directives(decision_id, current_tier, sla_risk_score),
    )
