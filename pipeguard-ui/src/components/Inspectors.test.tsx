import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { CostFormulaInspector } from './CostFormulaInspector';
import { RepairDiffInspector } from './RepairDiffInspector';
import type {
  CodeRepairPatch,
  EventDecisionRecord,
  LineageGraph,
  RelateModelContext,
} from '../types/pipeguard';

const fraudRecord: EventDecisionRecord = {
  event: {
    event_id: 'ev-fraud',
    timestamp: '2026-12-07T05:15:10Z',
    hook_phase: 'pre_execute',
    orchestrator: 'airflow',
    dag_id: 'risk_hourly',
    task_id: 'dbt_run_fraud_features',
    dbt_model: 'fraud_features',
    run_id: 'run-1',
    try_number: 1,
    idempotency_key: 'k1',
    event_type: 'VOLUME_SPIKE',
    environment: 'production',
    source_mode: 'live',
    domain: 'fraud',
    compute: { current_tier: 'md-8vcpu', estimated_run_cost_usd: 12, avg_duration_sec: 900 },
    telemetry: { row_count: 18400000, baseline_row_count: 4800000, volume_multiplier: 3.83 },
    sla: {
      deadline_minutes: 45,
      sla_clock_utc: '06:00',
      business_criticality: 'critical',
      breach_cost_per_hour: 5000,
      inherited_from: null,
      downstream_consumers: ['realtime_fraud_api'],
    },
  },
  decision: {
    decision_id: 'dec-fraud',
    event_id: 'ev-fraud',
    decision_provider: 'gemini-decision-1',
    action: 'SCALE_UP',
    sla_risk_score: 8.9,
    confidence: 0.94,
    latency_ms: 184,
    output_tokens: 0,
    autonomy_mode: 'COPILOT',
    execution_status: 'PENDING_APPROVAL',
    policy_version_sha: 'sha256:8f41c09e2a7b4d31',
    cost_breakdown: [
      {
        action: 'RUN_NOW',
        target_tier: 'md-8vcpu',
        compute_usd: 12,
        breach_probability: 0.62,
        expected_delay_hours: 0.5,
        expected_breach_cost_usd: 1550,
        total_expected_cost_usd: 1562,
        selected: false,
        blocked_by_policy: null,
      },
      {
        action: 'DEFER',
        target_tier: 'md-8vcpu',
        compute_usd: 7.2,
        breach_probability: 0.98,
        expected_delay_hours: 1.0,
        expected_breach_cost_usd: 4900,
        total_expected_cost_usd: 4907.2,
        selected: false,
        blocked_by_policy: 'sla_deadline_guard',
      },
      {
        action: 'DOWNGRADE',
        target_tier: 'sm-4vcpu',
        compute_usd: 6,
        breach_probability: 0.89,
        expected_delay_hours: 0.75,
        expected_breach_cost_usd: 3337.5,
        total_expected_cost_usd: 3343.5,
        selected: false,
        blocked_by_policy: null,
      },
      {
        action: 'SCALE_UP',
        target_tier: 'lg-16vcpu',
        compute_usd: 24,
        breach_probability: 0.04,
        expected_delay_hours: 0.25,
        expected_breach_cost_usd: 50,
        total_expected_cost_usd: 74,
        selected: true,
        blocked_by_policy: null,
      },
    ],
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
    created_at: '2026-12-07T05:15:10Z',
  },
};

const lineage: LineageGraph = {
  model: 'fraud_features',
  nodes: [
    { id: 'raw_orders', node_type: 'source', criticality: 'critical', breach_cost_per_hour: 5000, inherited_from: 'fraud_features' },
    { id: 'stg_orders', node_type: 'staging', criticality: 'critical', breach_cost_per_hour: 5000, inherited_from: 'fraud_features' },
    { id: 'fraud_features', node_type: 'mart', criticality: 'critical', breach_cost_per_hour: 5000, inherited_from: null },
  ],
  edges: [
    { source_node: 'raw_orders', target_node: 'stg_orders' },
    { source_node: 'stg_orders', target_node: 'fraud_features' },
  ],
};

const passingPatch: CodeRepairPatch = {
  patch_id: 'patch-ok',
  decision_id: 'dec-rep',
  event_id: 'ev-rep',
  repair_provider: 'local:muse-glimmer',
  file_path: 'models/marts/fct_revenue.sql',
  language: 'sql',
  root_cause: 'stg_orders tablosunda gross_amt_usd kolonu gross_amount_usd olarak değişti.',
  summary: 'Fix gross_amount_usd reference',
  unified_diff: '--- a/models/marts/fct_revenue.sql\n+++ b/models/marts/fct_revenue.sql\n@@ -1,3 +1,3 @@\n SELECT\n-  SUM(o.gross_amt_usd)\n+  SUM(o.gross_amount_usd)',
  patched_code: 'SELECT SUM(o.gross_amount_usd)',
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
  pr_branch: 'pipeguard/fix-fct-revenue-patcho',
  pr_url: null,
  status: 'PR_READY',
  generation_latency_ms: 1200,
  created_at: '2026-12-07T06:10:00Z',
};

describe('CostFormulaInspector', () => {
  it('renders 4-action cost equation, SLA guard block, lineage and approve action', () => {
    const onApprove = vi.fn();
    render(
      <CostFormulaInspector
        record={fraudRecord}
        confidenceThreshold={0.85}
        lineage={lineage}
        onApprove={onApprove}
        onReject={vi.fn()}
      />,
    );

    expect(screen.getByText('Maliyet denklemi')).toBeInTheDocument();
    expect(screen.getByText('$74.00')).toBeInTheDocument();
    expect(screen.getByText('$1,562.00')).toBeInTheDocument();
    expect(screen.getByText('SLA sınırı')).toBeInTheDocument();
    expect(screen.getByText('stg_orders')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Onayla' }));
    expect(onApprove).toHaveBeenCalledWith('dec-fraud');
  });

  it('shows Neo4j Relate blast radius summary when modelContext is provided', () => {
    const modelContext: RelateModelContext = {
      model: 'fraud_features',
      blast_radius: {
        model: 'fraud_features',
        downstream: [],
        downstream_count: 2,
        total_blast_radius_usd_per_hr: 7500,
        recent_incidents: 1,
        recent_rejections: 1,
        cypher: 'MATCH (m:Model) RETURN m',
        query_ms: 0.61,
      },
      policies: [],
      repair_memory: {
        model: 'fraud_features',
        scope_models: ['fraud_features'],
        operator_feedback: [],
        verified_repairs: [],
        downstream_dependents: [],
        cypher: 'MATCH (f:Feedback) RETURN f',
        query_ms: 0.25,
      },
      total_query_ms: 0.86,
    };

    render(
      <CostFormulaInspector
        record={fraudRecord}
        confidenceThreshold={0.85}
        lineage={lineage}
        modelContext={modelContext}
        onApprove={vi.fn()}
        onReject={vi.fn()}
      />,
    );

    expect(screen.getByText('Etki yarıçapı (Neo4j Relate)')).toBeInTheDocument();
    expect(screen.getByText('0.61 ms Cypher')).toBeInTheDocument();
    expect(screen.getByText(/2 downstream · toplam \$7,500\/sa risk · 1 reddedilen onarım/)).toBeInTheDocument();
  });
});

describe('RepairDiffInspector', () => {
  it('shows verified dbt build proof and unlocks PR creation for PR_READY patches', () => {
    const onOpenPR = vi.fn();
    render(
      <RepairDiffInspector
        patch={passingPatch}
        stage={undefined}
        autonomyMode="COPILOT"
        onOpenPR={onOpenPR}
        onReject={vi.fn()}
      />,
    );

    expect(screen.getByText(/dbt build --select fct_revenue\+/)).toBeInTheDocument();
    expect(screen.getByText(/3 model · 4 test/)).toBeInTheDocument();
    expect(screen.getByText('Değişiklik gerekçesi')).toBeInTheDocument();
    expect(screen.getByText('Fix gross_amount_usd reference')).toBeInTheDocument();
    expect(screen.getByText('order_date')).toBeInTheDocument();
    expect(screen.getByText('total_revenue')).toBeInTheDocument();
    expect(screen.getByText(/otomatik birleştirme kapalı/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Test edilmiş PR aç' }));
    expect(onOpenPR).toHaveBeenCalledWith('patch-ok');
  });

  it('renders schema warnings and downstream lineage inside the repair inspector', () => {
    const warnedPatch: CodeRepairPatch = {
      ...passingPatch,
      safety_checks: {
        ...passingPatch.safety_checks,
        warnings: ['Çıktı kolonu eksildi (avg_margin_pct) — downstream etkiyi doğrulayın'],
      },
    };

    render(
      <RepairDiffInspector
        patch={warnedPatch}
        stage={undefined}
        autonomyMode="COPILOT"
        lineage={lineage}
        activeModel="fraud_features"
        onOpenPR={vi.fn()}
        onReject={vi.fn()}
      />,
    );

    expect(screen.getByText(/Çıktı kolonu eksildi \(avg_margin_pct\)/)).toBeInTheDocument();
    expect(screen.getByText('stg_orders')).toBeInTheDocument();
  });

  it('locks PR creation when dbt build fails (ESCALATED_TO_HUMAN)', () => {
    const failedPatch: CodeRepairPatch = {
      ...passingPatch,
      patch_id: 'patch-fail',
      status: 'ESCALATED_TO_HUMAN',
      safety_checks: { syntax_valid: false, non_destructive: true, eligible_for_pr: false, warnings: [] },
      sandbox_verification: {
        ...passingPatch.sandbox_verification,
        passed: false,
        error_message: 'FAIL not_null_fct_revenue_total_revenue',
      },
    };

    render(
      <RepairDiffInspector
        patch={failedPatch}
        stage={undefined}
        autonomyMode="COPILOT"
        onOpenPR={vi.fn()}
        onReject={vi.fn()}
      />,
    );

    expect(screen.getByText(/PR açılmadı, insana devredildi/i)).toBeInTheDocument();
    expect(screen.getByText(/not_null_fct_revenue_total_revenue/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Test edilmiş PR aç' })).not.toBeInTheDocument();
  });
});
