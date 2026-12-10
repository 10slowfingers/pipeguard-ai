export type AutonomyMode = 'SHADOW' | 'COPILOT' | 'AUTOPILOT';

export type ActionType =
  | 'RUN_NOW'
  | 'DEFER'
  | 'DOWNGRADE'
  | 'SCALE_UP'
  | 'REPAIR_CODE'
  | 'ASK_HUMAN';

export type ExecutionStatus =
  | 'AUTO_APPLIED'
  | 'PENDING_APPROVAL'
  | 'APPROVED'
  | 'REJECTED'
  | 'SIMULATED';

export type PatchStatus =
  | 'GENERATING'
  | 'VERIFYING'
  | 'PR_READY'
  | 'PR_OPENED'
  | 'ESCALATED_TO_HUMAN'
  | 'REJECTED'
  | 'SIMULATED'
  | 'FAILED';

export interface ActionCostRow {
  action: 'RUN_NOW' | 'DEFER' | 'DOWNGRADE' | 'SCALE_UP';
  target_tier: string;
  compute_usd: number;
  breach_probability: number;
  expected_delay_hours: number;
  expected_breach_cost_usd: number;
  total_expected_cost_usd: number;
  selected: boolean;
  blocked_by_policy: string | null;
}

export interface PolicyOverride {
  policy_id: string;
  original_action: string;
  enforced_action: string;
  reason: string;
}

export interface ExecutionDirectives {
  applied: boolean;
  execute_immediately: boolean;
  target_tier: string;
  defer_seconds: number;
  approval_poll_url: string | null;
}

export interface PipelineEvent {
  event_id: string;
  timestamp: string;
  hook_phase: 'pre_execute' | 'on_failure';
  orchestrator: 'airflow' | 'dbt' | 'spark';
  dag_id: string;
  task_id: string;
  dbt_model: string | null;
  run_id: string;
  try_number: number;
  idempotency_key: string | null;
  event_type: string;
  environment: 'production' | 'staging';
  source_mode: 'live' | 'demo';
  domain: string;
  compute: {
    current_tier: string;
    estimated_run_cost_usd: number;
    avg_duration_sec: number;
    cpu_utilization_pct?: number | null;
    memory_utilization_pct?: number | null;
  };
  telemetry: {
    row_count: number;
    baseline_row_count: number;
    volume_multiplier: number;
    queue_delay_sec?: number;
  };
  sla: {
    deadline_minutes: number;
    sla_clock_utc?: string | null;
    business_criticality: 'deferrable' | 'low' | 'medium' | 'high' | 'critical';
    breach_cost_per_hour: number;
    inherited_from: string | null;
    downstream_consumers: string[];
  };
  error_context?: {
    error_class: string;
    traceback: string;
    file_path: string;
    language: 'sql' | 'python';
    source_code: string;
  } | null;
}

export interface DecisionResult {
  decision_id: string;
  event_id: string;
  decision_provider: string;
  action: ActionType;
  sla_risk_score: number;
  confidence: number;
  latency_ms: number;
  output_tokens: number;
  autonomy_mode: AutonomyMode;
  execution_status: ExecutionStatus;
  policy_version_sha: string;
  cost_breakdown: ActionCostRow[];
  policy_override: PolicyOverride | null;
  directives: ExecutionDirectives;
  estimated_cost_delta_usd: number;
  rationale_factors: string[];
  created_at: string;
}

export interface EventDecisionRecord {
  event: PipelineEvent;
  decision: DecisionResult;
}

export interface CodeRepairPatch {
  patch_id: string;
  decision_id: string;
  event_id: string;
  repair_provider: string;
  file_path: string;
  language: 'sql' | 'python';
  root_cause: string;
  summary: string;
  unified_diff: string;
  patched_code: string;
  safety_checks: {
    syntax_valid: boolean;
    non_destructive: boolean;
    eligible_for_pr: boolean;
    warnings: string[];
  };
  sandbox_verification: {
    engine: string;
    command: string;
    passed: boolean;
    execution_ms: number;
    dbt_models_passed: number;
    dbt_tests_passed: number;
    row_count_before: number;
    row_count_after: number;
    row_diff_pct: number;
    output_columns: string[];
    stdout_summary: string;
    error_message: string | null;
  };
  pr_branch: string | null;
  pr_url: string | null;
  status: PatchStatus;
  generation_latency_ms: number;
  graph_memory_used?: GraphMemoryUsed;
  created_at: string;
}

export interface GraphFeedbackItem {
  id?: string;
  verdict: string;
  reason: string;
  actor?: string;
  model: string;
  patch_id: string;
  file_path?: string;
  summary?: string;
  created_at: string;
}

export interface GraphMemoryUsed {
  query_ms: number;
  operator_feedback: GraphFeedbackItem[];
  verified_repairs_count: number;
  downstream_dependents: Array<{
    model: string;
    tier: string;
    breach_cost_per_hour: number;
  }>;
}

export interface RelateGraphNode {
  id: string;
  node_type: string;
  tier: string;
  breach_cost_per_hour: number;
  domain: string;
  inherited_from: string;
}

export interface RelateGraphOverview {
  engine: string;
  store_path: string;
  connected: boolean;
  counts: {
    models: number;
    policies: number;
    incidents: number;
    decisions: number;
    patches: number;
    feedbacks: number;
    relationships: number;
  };
  nodes: RelateGraphNode[];
  edges: Array<{ source: string; target: string; rel_type: string }>;
  recent_patches: Array<{
    patch_id: string;
    status: string;
    model: string;
    summary: string;
  }>;
  recent_feedback: GraphFeedbackItem[];
  presets: Array<{ id: string; label: string }>;
  query_ms: number;
}

export interface RelateModelContext {
  model: string;
  blast_radius: {
    model: string;
    downstream: Array<{
      model: string;
      node_type: string;
      tier: string;
      breach_cost_per_hour: number;
      domain: string;
      hops: number;
    }>;
    downstream_count: number;
    total_blast_radius_usd_per_hr: number;
    recent_incidents: number;
    recent_rejections: number;
    cypher: string;
    query_ms: number;
  };
  policies: Array<{ id: string; description: string; override_action: string }>;
  repair_memory: {
    model: string;
    scope_models: string[];
    operator_feedback: GraphFeedbackItem[];
    verified_repairs: Array<{
      patch_id: string;
      model: string;
      root_cause: string;
      summary: string;
      status: string;
      created_at: string;
    }>;
    downstream_dependents: Array<{
      model: string;
      tier: string;
      breach_cost_per_hour: number;
    }>;
    cypher: string;
    query_ms: number;
  };
  total_query_ms: number;
}

export interface RelateAskResponse {
  question: string;
  preset_id: string | null;
  cypher: string;
  columns: string[];
  rows: Array<Record<string, unknown>>;
  query_ms: number;
  error: string | null;
}

export interface MetricsSummary {
  saved_compute_usd: number;
  simulated_saved_usd: number;
  total_ai_cost_usd: number;
  zero_output_token_ratio_pct: number;
  sla_breaches_prevented: number;
  verified_prs_opened: number;
  escalated_to_human_count: number;
  avg_decision_latency_ms: number;
  pending_approvals_count: number;
}

export interface ProviderOption {
  id: string;
  model: string;
  local_only_code: boolean;
  active: boolean;
}

export interface ProviderConfig {
  decision_provider: string;
  repair_provider: string | null;
  local_only_code: boolean;
  available_repair_providers: ProviderOption[];
}

export interface PolicyProposal {
  policy_id: string;
  natural_language_rule: string;
  yaml_content: string;
  yaml_diff: string;
  compiled_rule: Record<string, unknown>;
  git_status: 'PENDING_MERGE' | 'MERGED' | 'REJECTED';
  is_active: boolean;
  created_at: string;
}

export interface PolicyPreviewResponse {
  compiled_rule: Record<string, unknown>;
  yaml_content: string;
  yaml_diff: string;
  impact_preview: {
    evaluated_events: number;
    affected_events: number;
    blocked_scale_ups: number;
    projected_extra_savings_usd: number;
  };
}

export interface CalibrationSimulation {
  threshold: number;
  current_threshold: number;
  evaluated_decisions: number;
  auto_applied_count: number;
  pending_approval_count: number;
  delta_auto_saved_usd: number;
  delta_manual_reviews: number;
}

export interface ShadowReport {
  window_days: number;
  total_decisions_evaluated: number;
  projected_savings_usd: number;
  would_defer_count: number;
  would_downgrade_count: number;
  verified_prs_count: number;
  human_escalation_rate_pct: number;
}

export interface AuditLogEntry {
  id: string;
  actor: string;
  action_type: string;
  entity_type: string;
  entity_id: string;
  before_state: Record<string, unknown> | null;
  after_state: Record<string, unknown> | null;
  created_at: string;
}

export interface IntegrationItem {
  provider: string;
  name: string;
  status: string;
  last_event_at: string | null;
}

export interface LineageGraph {
  model: string;
  nodes: Array<{
    id: string;
    node_type: string;
    criticality: string;
    breach_cost_per_hour: number;
    inherited_from: string | null;
  }>;
  edges: Array<{
    source_node: string;
    target_node: string;
  }>;
}

export interface WSEventEnvelope {
  type: string;
  sequence: number;
  timestamp: string;
  payload: unknown;
}
