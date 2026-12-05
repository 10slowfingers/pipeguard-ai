from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class ComputeSpec(BaseModel):
    current_tier: Literal["xs-2vcpu", "sm-4vcpu", "md-8vcpu", "lg-16vcpu", "xl-32vcpu"]
    estimated_run_cost_usd: float = Field(ge=0)
    avg_duration_sec: int = Field(ge=1)
    cpu_utilization_pct: float | None = Field(default=None, ge=0, le=100)
    memory_utilization_pct: float | None = Field(default=None, ge=0, le=100)


class TelemetrySpec(BaseModel):
    row_count: int = Field(ge=0)
    baseline_row_count: int = Field(ge=1)
    volume_multiplier: float = Field(ge=0)
    queue_delay_sec: int = Field(default=0, ge=0)


class SlaSpec(BaseModel):
    deadline_minutes: int = Field(ge=1)
    sla_clock_utc: str | None = None
    business_criticality: Literal["deferrable", "low", "medium", "high", "critical"] = "low"
    breach_cost_per_hour: float = Field(default=0.0, ge=0)
    inherited_from: str | None = None
    downstream_consumers: list[str] = Field(default_factory=list)


class SchemaDiff(BaseModel):
    table_name: str
    removed_columns: list[str] = Field(default_factory=list)
    added_columns: list[str] = Field(default_factory=list)
    renamed_columns: dict[str, str] = Field(default_factory=dict)


class ErrorContext(BaseModel):
    error_class: str
    traceback: str
    file_path: str
    language: Literal["sql", "python"]
    source_code: str
    schema_diff: SchemaDiff | None = None


class PipelineEvent(BaseModel):
    event_id: UUID = Field(default_factory=uuid4)
    timestamp: datetime
    hook_phase: Literal["pre_execute", "on_failure"] = "pre_execute"
    orchestrator: Literal["airflow", "dbt", "spark"]
    dag_id: str = Field(min_length=1, max_length=128)
    task_id: str = Field(min_length=1, max_length=128)
    dbt_model: str | None = None
    run_id: str = Field(min_length=1, max_length=128)
    try_number: int = Field(default=1, ge=1)
    idempotency_key: str | None = Field(default=None, max_length=160)
    event_type: Literal[
        "TASK_QUEUED",
        "VOLUME_SPIKE",
        "OOM_ERROR",
        "SCHEMA_DRIFT",
        "SQL_ERROR",
        "OVERPROVISIONED_RUN",
    ]
    environment: Literal["production", "staging"] = "production"
    source_mode: Literal["live", "demo"] = "live"
    domain: str = "core_etl"
    compute: ComputeSpec
    telemetry: TelemetrySpec
    sla: SlaSpec
    error_context: ErrorContext | None = None

    def resolved_idempotency_key(self) -> str:
        return self.idempotency_key or (
            f"{self.dag_id}:{self.task_id}:{self.run_id}:{self.hook_phase}:{self.try_number}"
        )


class ActionCostBreakdown(BaseModel):
    action: Literal["RUN_NOW", "DEFER", "DOWNGRADE", "SCALE_UP"]
    target_tier: str
    compute_usd: float
    breach_probability: float
    expected_delay_hours: float
    expected_breach_cost_usd: float
    total_expected_cost_usd: float
    selected: bool
    blocked_by_policy: str | None = None


class PolicyOverrideOut(BaseModel):
    policy_id: str
    original_action: str
    enforced_action: str
    reason: str


class DirectivesOut(BaseModel):
    applied: bool
    execute_immediately: bool
    target_tier: str
    defer_seconds: int
    approval_poll_url: str | None = None


class DecisionResult(BaseModel):
    decision_id: UUID
    event_id: UUID
    decision_provider: str
    action: Literal["RUN_NOW", "DEFER", "DOWNGRADE", "SCALE_UP", "REPAIR_CODE", "ASK_HUMAN"]
    sla_risk_score: float = Field(ge=0.0, le=10.0)
    confidence: float = Field(ge=0.0, le=1.0)
    latency_ms: float = Field(ge=0.0)
    output_tokens: int = Field(default=0, ge=0)
    autonomy_mode: Literal["SHADOW", "COPILOT", "AUTOPILOT"]
    execution_status: Literal["AUTO_APPLIED", "PENDING_APPROVAL", "APPROVED", "REJECTED", "SIMULATED"]
    policy_version_sha: str
    cost_breakdown: list[ActionCostBreakdown]
    policy_override: PolicyOverrideOut | None = None
    directives: DirectivesOut
    estimated_cost_delta_usd: float
    rationale_factors: list[str]
    created_at: datetime


class EventDecisionResponse(BaseModel):
    event: PipelineEvent
    decision: DecisionResult
