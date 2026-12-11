import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { DecisionLedger } from './DecisionLedger';
import { SideRail } from './SideRail';
import { TelemetryStrip } from './TelemetryStrip';
import { TopBar } from './TopBar';
import type { EventDecisionRecord, MetricsSummary } from '../types/pipeguard';

const metrics: MetricsSummary = {
  saved_compute_usd: 1482.6,
  simulated_saved_usd: 312.4,
  total_ai_cost_usd: 0.0042,
  zero_output_token_ratio_pct: 95.0,
  sla_breaches_prevented: 19,
  verified_prs_opened: 7,
  escalated_to_human_count: 2,
  avg_decision_latency_ms: 184.2,
  pending_approvals_count: 2,
};

const makeRec = (
  id: string,
  model: string,
  action: 'SCALE_UP' | 'DEFER' | 'RUN_NOW' | 'REPAIR_CODE',
  status: 'AUTO_APPLIED' | 'PENDING_APPROVAL',
  inheritedFrom: string | null = null,
  costDelta = 0,
): EventDecisionRecord => ({
  event: {
    event_id: `ev-${id}`,
    timestamp: '2026-12-07T05:15:10Z',
    hook_phase: action === 'REPAIR_CODE' ? 'on_failure' : 'pre_execute',
    orchestrator: 'airflow',
    dag_id: `dag_${model}`,
    task_id: `dbt_run_${model}`,
    dbt_model: model,
    run_id: `run-${id}`,
    try_number: 1,
    idempotency_key: `key-${id}`,
    event_type: 'VOLUME_SPIKE',
    environment: 'production',
    source_mode: 'live',
    domain: 'fraud',
    compute: { current_tier: 'md-8vcpu', estimated_run_cost_usd: 12, avg_duration_sec: 900 },
    telemetry: { row_count: 1000, baseline_row_count: 500, volume_multiplier: 2 },
    sla: {
      deadline_minutes: 45,
      business_criticality: inheritedFrom ? 'critical' : 'deferrable',
      breach_cost_per_hour: inheritedFrom ? 5000 : 0,
      inherited_from: inheritedFrom,
      downstream_consumers: [],
    },
  },
  decision: {
    decision_id: `dec-${id}`,
    event_id: `ev-${id}`,
    decision_provider: 'gemini-decision-1',
    action,
    sla_risk_score: action === 'SCALE_UP' ? 8.9 : 1.5,
    confidence: 0.94,
    latency_ms: 184,
    output_tokens: 0,
    autonomy_mode: 'COPILOT',
    execution_status: status,
    policy_version_sha: 'sha256:abc',
    cost_breakdown: [],
    policy_override: null,
    directives: {
      applied: status === 'AUTO_APPLIED',
      execute_immediately: true,
      target_tier: 'md-8vcpu',
      defer_seconds: 0,
      approval_poll_url: null,
    },
    estimated_cost_delta_usd: costDelta,
    rationale_factors: [],
    created_at: '2026-12-07T05:15:10Z',
  },
});

describe('TopBar and TelemetryStrip', () => {
  it('switches autonomy mode and shows Shadow notice bar only in SHADOW mode', () => {
    const onModeChange = vi.fn();
    const onOpenPolicy = vi.fn();

    const { rerender } = render(
      <TopBar
        autonomyMode="COPILOT"
        wsConnected={true}
        onModeChange={onModeChange}
        onOpenPolicy={onOpenPolicy}
      />,
    );

    expect(screen.queryByText(/Shadow mode:/)).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('radio', { name: 'Shadow' }));
    expect(onModeChange).toHaveBeenCalledWith('SHADOW');

    rerender(
      <TopBar
        autonomyMode="SHADOW"
        wsConnected={true}
        onModeChange={onModeChange}
        onOpenPolicy={onOpenPolicy}
      />,
    );
    expect(screen.getByText(/Shadow mode:/)).toBeInTheDocument();
  });

  it('displays simulated savings label in SHADOW mode and live savings otherwise', () => {
    const { rerender } = render(<TelemetryStrip metrics={metrics} autonomyMode="COPILOT" />);
    expect(screen.getByText('Savings')).toBeInTheDocument();
    expect(screen.getByText('$1,482.60')).toBeInTheDocument();

    rerender(<TelemetryStrip metrics={metrics} autonomyMode="SHADOW" />);
    expect(screen.getByText('Simulated savings')).toBeInTheDocument();
    expect(screen.getByText('$312.40')).toBeInTheDocument();
  });
});

describe('DecisionLedger', () => {
  it('renders empty onboarding state when there are no records', () => {
    render(
      <DecisionLedger
        records={[]}
        patchesByDecisionId={{}}
        selectedDecisionId={null}
        bufferedCount={0}
        onSelect={vi.fn()}
        onFlushBuffer={vi.fn()}
        onScrollLockChange={vi.fn()}
        onGoToIntegrations={vi.fn()}
      />,
    );
    expect(screen.getByText('pip install pipeguard-airflow')).toBeInTheDocument();
  });

  it('filters records, displays lineage inheritance tag and selects clicked row', () => {
    const onSelect = vi.fn();
    const records = [
      makeRec('1', 'stg_orders', 'RUN_NOW', 'AUTO_APPLIED', 'fraud_features', 0),
      makeRec('2', 'fraud_features', 'SCALE_UP', 'PENDING_APPROVAL', null, -12),
      makeRec('3', 'marketing_weekly', 'DEFER', 'AUTO_APPLIED', null, 14.8),
    ];

    render(
      <DecisionLedger
        records={records}
        patchesByDecisionId={{}}
        selectedDecisionId="dec-1"
        bufferedCount={2}
        onSelect={onSelect}
        onFlushBuffer={vi.fn()}
        onScrollLockChange={vi.fn()}
        onGoToIntegrations={vi.fn()}
      />,
    );

    expect(screen.getByText('↳ critical')).toBeInTheDocument();
    expect(screen.getByText('2 new decisions')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Pending (1)' }));
    expect(screen.getByText('fraud_features')).toBeInTheDocument();
    expect(screen.queryByText('marketing_weekly')).not.toBeInTheDocument();

    fireEvent.click(screen.getByText('fraud_features'));
    expect(onSelect).toHaveBeenCalledWith('dec-2');
  });
});

describe('SideRail', () => {
  it('toggles between collapsed icon rail and expanded labeled sidebar', () => {
    const onSelect = vi.fn();
    render(<SideRail activeTab="stream" onSelect={onSelect} />);

    const expandBtn = screen.getByRole('button', { name: 'Expand sidebar' });
    expect(expandBtn).toHaveAttribute('aria-expanded', 'false');
    expect(screen.queryByText('Connected graph')).not.toBeInTheDocument();

    fireEvent.click(expandBtn);
    const collapseBtn = screen.getByRole('button', { name: 'Collapse sidebar' });
    expect(collapseBtn).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByText('Connected graph')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Connected graph' }));
    expect(onSelect).toHaveBeenCalledWith('graph');

    fireEvent.click(collapseBtn);
    expect(screen.getByRole('button', { name: 'Expand sidebar' })).toHaveAttribute(
      'aria-expanded',
      'false',
    );
    expect(screen.queryByText('Connected graph')).not.toBeInTheDocument();
  });
});
