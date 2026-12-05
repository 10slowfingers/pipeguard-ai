from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

from app.services.cost_formula import ActionCostRow, CostFormulaResult

DAY_NAMES: tuple[str, ...] = (
    "MONDAY",
    "TUESDAY",
    "WEDNESDAY",
    "THURSDAY",
    "FRIDAY",
    "SATURDAY",
    "SUNDAY",
)


@dataclass(frozen=True)
class PolicyOverride:
    policy_id: str
    original_action: str
    enforced_action: str
    reason: str


@dataclass(frozen=True)
class PolicyOutcome:
    final_action: str
    target_tier: str
    defer_minutes: int | None
    estimated_cost_delta_usd: float
    policy_version_sha: str
    policy_override: PolicyOverride | None
    breakdown: list[ActionCostRow]


class YamlPolicyEngine:
    """Deterministic post-model policy engine backed by policies/pipeguard_policy.yaml (SSOT)."""

    def __init__(self, policies: list[dict[str, Any]], version_sha: str) -> None:
        self._policies = policies
        self.version_sha = version_sha

    @classmethod
    def from_file(cls, path: Path) -> YamlPolicyEngine:
        if not path.exists():
            return cls(policies=[], version_sha="sha256:empty")
        raw = path.read_bytes()
        digest = f"sha256:{hashlib.sha256(raw).hexdigest()}"
        parsed = yaml.safe_load(raw.decode("utf-8")) or {}
        policies = parsed.get("policies") or []
        return cls(policies=policies, version_sha=digest)

    @staticmethod
    def _matches(rule: dict[str, Any], domain: str, day_name: str, proposed_action: str) -> bool:
        when = rule.get("when") or {}
        if when.get("proposed_action") and when["proposed_action"] != proposed_action:
            return False
        days = when.get("days_of_week")
        if days and day_name not in [d.upper() for d in days]:
            return False
        include_domains = when.get("domains")
        if include_domains and domain not in include_domains:
            return False
        exclude_domains = when.get("exclude_domains")
        if exclude_domains and domain in exclude_domains:
            return False
        return True

    def apply(
        self,
        formula: CostFormulaResult,
        domain: str,
        occurred_at: datetime,
        deadline_minutes: int,
        avg_duration_sec: int,
        volume_multiplier: float,
        defer_minutes: int = 60,
    ) -> PolicyOutcome:
        blocked: dict[str, str] = {}
        day_name = DAY_NAMES[occurred_at.weekday()]

        # Hard SLA Deadline Guard (G1.2): DEFER can never finish past the SLA deadline
        est_run_sec = avg_duration_sec * max(volume_multiplier, 0.1)
        if (defer_minutes * 60) + est_run_sec > (deadline_minutes * 60):
            blocked["DEFER"] = "sla_deadline_guard"

        final_action = formula.selected_action
        override: PolicyOverride | None = None

        # Evaluate deterministic YAML policies AFTER model + cost formula
        for rule in self._policies:
            if self._matches(rule, domain=domain, day_name=day_name, proposed_action=final_action):
                rule_id = str(rule.get("id", "unnamed_policy"))
                then = rule.get("then") or {}
                enforced = str(then.get("override_action", "RUN_NOW"))
                reason = str(then.get("reason", f"Overridden by {rule_id}"))
                blocked[final_action] = rule_id
                override = PolicyOverride(
                    policy_id=rule_id,
                    original_action=final_action,
                    enforced_action=enforced,
                    reason=reason,
                )
                final_action = enforced
                break

        # If selected/enforced action is blocked (e.g. DEFER past SLA), fall back safely
        if final_action in blocked:
            if override is not None:
                final_action = "RUN_NOW"
                override = PolicyOverride(
                    policy_id=override.policy_id,
                    original_action=override.original_action,
                    enforced_action=final_action,
                    reason=f"{override.reason} (DEFER SLA sınırını aştığı için RUN_NOW seçildi)",
                )
            else:
                unblocked = [r for r in formula.breakdown if r.action not in blocked]
                final_action = min(unblocked, key=lambda r: r.total_expected_cost_usd).action if unblocked else "RUN_NOW"

        breakdown = [
            ActionCostRow(
                **{
                    **r.__dict__,
                    "selected": r.action == final_action,
                    "blocked_by_policy": blocked.get(r.action),
                }
            )
            for r in formula.breakdown
        ]

        selected_row = next(r for r in breakdown if r.action == final_action)
        run_now_row = next(r for r in breakdown if r.action == "RUN_NOW")
        cost_delta = round(run_now_row.compute_usd - selected_row.compute_usd, 2)

        return PolicyOutcome(
            final_action=final_action,
            target_tier=selected_row.target_tier,
            defer_minutes=defer_minutes if final_action == "DEFER" else None,
            estimated_cost_delta_usd=cost_delta,
            policy_version_sha=self.version_sha,
            policy_override=override,
            breakdown=breakdown,
        )
