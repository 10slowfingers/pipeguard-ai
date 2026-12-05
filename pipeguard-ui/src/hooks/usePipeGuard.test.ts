import { describe, expect, it } from 'vitest';
import {
  initialControlTowerState,
  reduceStreamEnvelope,
  type ControlTowerState,
} from './usePipeGuard';
import type { CodeRepairPatch, EventDecisionRecord } from '../types/pipeguard';

const sampleRecord = (id: string, action: 'SCALE_UP' | 'DEFER' = 'SCALE_UP'): EventDecisionRecord => ({
  event: {
    event_id: `ev-${id}`,
    timestamp: '2026-12-07T05:15:10Z',
    hook_phase: 'pre_execute',
    orchestrator: 'airflow',
    dag_id: 'risk_hourly',
    task_id: 'dbt_run_fraud_features',
    dbt_model: 'fraud_features',
    run_id: `run-${id}`,
    try_number: 1,
    idempotency_key: `key-${id}`,
    event_type: 'VOLUME_SPIKE',
    environment: 'production',
    source_mode: 'live',
    domain: 'fraud',
    compute: { current_tier: 'md-8vcpu', estimated_run_cost_usd: 12, avg_duration_sec: 900 },
    telemetry: { row_count: 18400000, baseline_row_count: 4800000, volume_multiplier: 3.83 },
    sla: {
      deadline_minutes: 45,
      business_criticality: 'critical',
      breach_cost_per_hour: 5000,
      inherited_from: null,
      downstream_consumers: ['realtime_fraud_api'],
    },
  },
  decision: {
    decision_id: `dec-${id}`,
    event_id: `ev-${id}`,
    decision_provider: 'gemini-decision-1',
    action,
    sla_risk_score: 8.9,
    confidence: 0.94,
    latency_ms: 184,
    output_tokens: 0,
    autonomy_mode: 'COPILOT',
    execution_status: 'PENDING_APPROVAL',
    policy_version_sha: 'sha256:abc',
    cost_breakdown: [],
    policy_override: null,
    directives: {
      applied: false,
      execute_immediately: true,
      target_tier: 'md-8vcpu',
      defer_seconds: 0,
      approval_poll_url: null,
    },
    estimated_cost_delta_usd: -12,
    rationale_factors: [],
    created_at: '2026-12-07T05:15:10.184Z',
  },
});

const samplePatch: CodeRepairPatch = {
  patch_id: 'patch-1',
  decision_id: 'dec-1',
  event_id: 'ev-1',
  repair_provider: 'local:muse-glimmer',
  file_path: 'models/marts/fct_revenue.sql',
  language: 'sql',
  root_cause: 'Column renamed',
  summary: 'Fix column name',
  unified_diff: '-old\n+new',
  patched_code: 'SELECT 1',
  safety_checks: { syntax_valid: true, non_destructive: true, eligible_for_pr: true, warnings: [] },
  sandbox_verification: {
    engine: 'dbt-duckdb',
    command: 'dbt build --select fct_revenue+',
    passed: true,
    execution_ms: 612,
    dbt_models_passed: 3,
    dbt_tests_passed: 4,
    row_count_before: 4820,
    row_count_after: 4820,
    row_diff_pct: 0,
    output_columns: ['order_date', 'region_id', 'total_revenue'],
    stdout_summary: 'OK',
    error_message: null,
  },
  pr_branch: 'pipeguard/fix-fct-revenue-patch1',
  pr_url: null,
  status: 'PR_READY',
  generation_latency_ms: 1200,
  created_at: '2026-12-07T05:16:00Z',
};

describe('reduceStreamEnvelope', () => {
  it('prepends incoming decision.created without duplicates and buffers when scroll-locked', () => {
    const rec1 = sampleRecord('1');
    const rec2 = sampleRecord('2', 'DEFER');

    let state: ControlTowerState = initialControlTowerState();
    state = reduceStreamEnvelope(state, {
      type: 'decision.created',
      sequence: 1,
      timestamp: '2026-12-07T05:15:11Z',
      payload: rec1,
    });
    expect(state.records).toHaveLength(1);
    expect(state.selectedDecisionId).toBe('dec-1');

    // Duplicate event is ignored cleanly
    state = reduceStreamEnvelope(state, {
      type: 'decision.created',
      sequence: 2,
      timestamp: '2026-12-07T05:15:12Z',
      payload: rec1,
    });
    expect(state.records).toHaveLength(1);

    // When scroll-locked, new events buffer instead of shifting the list
    state = { ...state, isScrollLocked: true };
    state = reduceStreamEnvelope(state, {
      type: 'decision.created',
      sequence: 3,
      timestamp: '2026-12-07T05:15:13Z',
      payload: rec2,
    });
    expect(state.records).toHaveLength(1);
    expect(state.bufferedRecords).toHaveLength(1);
  });

  it('tracks live patch progress stages, autonomy changes and provider switches', () => {
    let state = initialControlTowerState();
    state = reduceStreamEnvelope(state, {
      type: 'patch.generating',
      sequence: 1,
      timestamp: '2026-12-07T05:15:11Z',
      payload: { decision_id: 'dec-1', repair_provider: 'local:muse-glimmer' },
    });
    expect(state.patchStages['dec-1']).toBe('GENERATING');

    state = reduceStreamEnvelope(state, {
      type: 'patch.verifying',
      sequence: 2,
      timestamp: '2026-12-07T05:15:12Z',
      payload: { decision_id: 'dec-1', command: 'dbt build --select fct_revenue+' },
    });
    expect(state.patchStages['dec-1']).toBe('VERIFYING');

    state = reduceStreamEnvelope(state, {
      type: 'patch.generated',
      sequence: 3,
      timestamp: '2026-12-07T05:15:13Z',
      payload: samplePatch,
    });
    expect(state.patchesByDecisionId['dec-1']?.status).toBe('PR_READY');
    expect(state.patchStages['dec-1']).toBeUndefined();

    state = reduceStreamEnvelope(state, {
      type: 'autonomy.changed',
      sequence: 4,
      timestamp: '2026-12-07T05:15:14Z',
      payload: { mode: 'SHADOW', confidence_threshold: 0.9 },
    });
    expect(state.autonomyMode).toBe('SHADOW');
    expect(state.confidenceThreshold).toBe(0.9);

    state = reduceStreamEnvelope(state, {
      type: 'provider.changed',
      sequence: 5,
      timestamp: '2026-12-07T05:15:15Z',
      payload: { repair_provider: 'local:muse-glimmer', local_only_code: true },
    });
    expect(state.providers.repair_provider).toBe('local:muse-glimmer');
    expect(state.providers.local_only_code).toBe(true);
  });
});
