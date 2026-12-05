from __future__ import annotations

import difflib
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from app.schemas.events import EventDecisionResponse
from app.services.cost_formula import ActionCostRow, CostFormulaResult
from app.services.yaml_policy_engine import YamlPolicyEngine


@dataclass(frozen=True)
class PolicyImpactPreview:
    evaluated_events: int
    affected_events: int
    blocked_scale_ups: int
    projected_extra_savings_usd: float


@dataclass(frozen=True)
class PolicyPreviewResult:
    compiled_rule: dict[str, Any]
    yaml_content: str
    yaml_diff: str
    impact: PolicyImpactPreview


class _IndentedDumper(yaml.SafeDumper):
    def increase_indent(self, flow: bool = False, indentless: bool = False):
        return super().increase_indent(flow, False)


def _dump_yaml(doc: dict[str, Any]) -> str:
    return yaml.dump(doc, Dumper=_IndentedDumper, sort_keys=False, allow_unicode=True, indent=2)


def _render_yaml_diff(current_text: str, proposed_text: str) -> str:
    lines = difflib.unified_diff(
        current_text.splitlines(keepends=True),
        proposed_text.splitlines(keepends=True),
        fromfile="a/policies/pipeguard_policy.yaml",
        tofile="b/policies/pipeguard_policy.yaml",
    )
    return "".join(lines)


def _simulate_impact(
    compiled_rule: dict[str, Any],
    records: list[EventDecisionResponse],
) -> PolicyImpactPreview:
    temp_engine = YamlPolicyEngine(policies=[compiled_rule], version_sha="sha256:preview")
    evaluated = 0
    affected = 0
    blocked_scale_ups = 0
    extra_savings = 0.0

    for rec in records:
        if not rec.decision.cost_breakdown:
            continue
        evaluated += 1
        rows = [
            ActionCostRow(
                action=r.action,
                target_tier=r.target_tier,
                compute_usd=r.compute_usd,
                breach_probability=r.breach_probability,
                expected_delay_hours=r.expected_delay_hours,
                expected_breach_cost_usd=r.expected_breach_cost_usd,
                total_expected_cost_usd=r.total_expected_cost_usd,
                selected=r.selected,
                blocked_by_policy=None,
            )
            for r in rec.decision.cost_breakdown
        ]
        selected_row = next((r for r in rows if r.selected), rows[0])
        formula = CostFormulaResult(
            selected_action=selected_row.action,
            target_tier=selected_row.target_tier,
            defer_minutes=60 if selected_row.action == "DEFER" else None,
            confidence=rec.decision.confidence,
            estimated_cost_delta_usd=rec.decision.estimated_cost_delta_usd,
            breakdown=rows,
        )
        outcome = temp_engine.apply(
            formula=formula,
            domain=rec.event.domain,
            occurred_at=rec.event.timestamp,
            deadline_minutes=rec.event.sla.deadline_minutes,
            avg_duration_sec=rec.event.compute.avg_duration_sec,
            volume_multiplier=rec.event.telemetry.volume_multiplier,
        )
        if outcome.policy_override is not None:
            affected += 1
            if outcome.policy_override.original_action == "SCALE_UP":
                blocked_scale_ups += 1
            new_row = next(r for r in outcome.breakdown if r.action == outcome.final_action)
            extra_savings += max(0.0, selected_row.compute_usd - new_row.compute_usd)

    return PolicyImpactPreview(
        evaluated_events=evaluated,
        affected_events=affected,
        blocked_scale_ups=blocked_scale_ups,
        projected_extra_savings_usd=round(extra_savings, 2),
    )


async def preview_policy(
    natural_language_rule: str,
    repair_provider: Any,
    yaml_path: Path,
    historical_records: list[EventDecisionResponse],
) -> PolicyPreviewResult:
    compiled_rule = await repair_provider.compile_policy(natural_language_rule)
    current_text = yaml_path.read_text(encoding="utf-8") if yaml_path.exists() else "version: 1\npolicies: []\n"
    doc = yaml.safe_load(current_text) or {"version": 1, "policies": []}
    policies = list(doc.get("policies") or [])
    if any(p.get("id") == compiled_rule["id"] for p in policies):
        raise ValueError(f"Policy id '{compiled_rule['id']}' already exists")

    proposed_doc = {"version": doc.get("version", 1), "policies": [*policies, compiled_rule]}
    proposed_text = _dump_yaml(proposed_doc)
    snippet = yaml.safe_dump([compiled_rule], sort_keys=False, allow_unicode=True, indent=2)
    diff = _render_yaml_diff(current_text, proposed_text)
    impact = _simulate_impact(compiled_rule, historical_records)

    return PolicyPreviewResult(
        compiled_rule=compiled_rule,
        yaml_content=snippet,
        yaml_diff=diff,
        impact=impact,
    )


def merge_policy_to_yaml(compiled_rule: dict[str, Any], yaml_path: Path) -> YamlPolicyEngine:
    """Atomically appends a compiled policy rule to pipeguard_policy.yaml and reloads the engine."""
    current_text = yaml_path.read_text(encoding="utf-8") if yaml_path.exists() else "version: 1\npolicies: []\n"
    doc = yaml.safe_load(current_text) or {"version": 1, "policies": []}
    policies = list(doc.get("policies") or [])
    if any(p.get("id") == compiled_rule["id"] for p in policies):
        raise ValueError(f"Policy id '{compiled_rule['id']}' already exists")

    updated_doc = {"version": doc.get("version", 1), "policies": [*policies, compiled_rule]}
    updated_text = _dump_yaml(updated_doc)

    yaml_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(yaml_path.parent), prefix=".policy_", suffix=".yaml")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(updated_text)
        os.replace(tmp_name, yaml_path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise

    return YamlPolicyEngine.from_file(yaml_path)
