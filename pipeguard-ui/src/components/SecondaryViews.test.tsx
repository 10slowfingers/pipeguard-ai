import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { IntegrationsView } from './IntegrationsView';
import { PolicyDrawer } from './PolicyDrawer';
import { ShadowAuditView } from './ShadowAuditView';

describe('PolicyDrawer', () => {
  it('previews YAML diff and What-If impact before creating and merging a policy PR', async () => {
    const onPreview = vi.fn().mockResolvedValue({
      compiled_rule: { id: 'no_weekend_scale' },
      yaml_content: '- id: no_weekend_scale',
      yaml_diff: '+++ b/policies/pipeguard_policy.yaml\n+  - id: no_weekend_scale',
      impact_preview: {
        evaluated_events: 50,
        affected_events: 8,
        blocked_scale_ups: 5,
        projected_extra_savings_usd: 214,
      },
    });
    const onCreate = vi.fn().mockResolvedValue({
      policy_id: 'pol-1',
      natural_language_rule: 'Hafta sonları finans hariç büyütme',
      yaml_content: '- id: no_weekend_scale',
      yaml_diff: '+  - id: no_weekend_scale',
      compiled_rule: {},
      git_status: 'PENDING_MERGE',
      is_active: false,
      created_at: '2026-12-07T00:00:00Z',
    });
    const onMerge = vi.fn();

    render(
      <PolicyDrawer
        open={true}
        policies={[
          {
            policy_id: 'pol-existing',
            natural_language_rule: 'Cuma marketing büyütme',
            yaml_content: '',
            yaml_diff: '',
            compiled_rule: {},
            git_status: 'PENDING_MERGE',
            is_active: false,
            created_at: '2026-12-07T00:00:00Z',
          },
        ]}
        onClose={vi.fn()}
        onPreview={onPreview}
        onCreate={onCreate}
        onMerge={onMerge}
      />,
    );

    fireEvent.change(screen.getByLabelText('Natural-language rule'), {
      target: { value: 'Do not scale up non-finance on weekends' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Preview YAML & impact' }));

    await waitFor(() => {
      expect(screen.getByText(/8 tasks would be affected/)).toBeInTheDocument();
      expect(screen.getByText(/\+\$214\.00/)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: 'Create YAML PR' }));
    await waitFor(() => expect(onCreate).toHaveBeenCalled());

    fireEvent.click(screen.getByRole('button', { name: 'Merge' }));
    expect(onMerge).toHaveBeenCalledWith('pol-existing');
  });
});

describe('IntegrationsView', () => {
  it('switches repair provider to local Glimmer and simulates confidence threshold', async () => {
    const onSwitchProvider = vi.fn();
    const onSimulate = vi.fn().mockResolvedValue({
      threshold: 0.8,
      current_threshold: 0.85,
      evaluated_decisions: 120,
      auto_applied_count: 98,
      pending_approval_count: 22,
      delta_auto_saved_usd: 340.5,
      delta_manual_reviews: -9,
    });
    const onSaveThreshold = vi.fn();

    render(
      <IntegrationsView
        providers={{
          decision_provider: 'gemini-decision-1',
          repair_provider: 'openrouter:meta/muse-spark-open',
          local_only_code: false,
          available_repair_providers: [
            { id: 'openrouter:meta/muse-spark-open', model: 'meta/muse-spark-open', local_only_code: false, active: true },
            { id: 'local:muse-glimmer', model: 'muse-glimmer', local_only_code: true, active: false },
          ],
        }}
        integrations={[
          { provider: 'airflow', name: 'Airflow Hook', status: 'CONNECTED', last_event_at: null },
        ]}
        confidenceThreshold={0.85}
        onSwitchProvider={onSwitchProvider}
        onSimulateCalibration={onSimulate}
        onSaveThreshold={onSaveThreshold}
      />,
    );

    fireEvent.click(screen.getByRole('radio', { name: /local:muse-glimmer/i }));
    expect(onSwitchProvider).toHaveBeenCalledWith('local:muse-glimmer');

    fireEvent.change(screen.getByLabelText('Confidence threshold'), { target: { value: '0.80' } });
    await waitFor(() => expect(screen.getByText(/\+\$340\.50/)).toBeInTheDocument());

    fireEvent.click(screen.getByRole('button', { name: 'Save threshold' }));
    expect(onSaveThreshold).toHaveBeenCalledWith(0.8);

    expect(screen.getByText('Airflow & dbt setup guide')).toBeInTheDocument();
    expect(screen.getByText('1. Install the Airflow hook package')).toBeInTheDocument();
    expect(screen.getByText('3. Attach fail-open hooks to your DAG')).toBeInTheDocument();
    expect(screen.getByText(/make_pre_execute_hook/)).toBeInTheDocument();
  });
});

describe('ShadowAuditView', () => {
  it('renders 14-day shadow summary, CSV export link and audit log rows', () => {
    render(
      <ShadowAuditView
        shadowReport={{
          window_days: 14,
          total_decisions_evaluated: 120,
          projected_savings_usd: 1795,
          would_defer_count: 42,
          would_downgrade_count: 18,
          verified_prs_count: 7,
          human_escalation_rate_pct: 8.3,
        }}
        auditLogs={[
          {
            id: 'aud-1',
            actor: 'operator',
            action_type: 'PROVIDER_CHANGED',
            entity_type: 'system_state',
            entity_id: 'providers',
            before_state: { repair_provider: 'openrouter:meta/muse-spark-open' },
            after_state: { repair_provider: 'local:muse-glimmer' },
            created_at: '2026-12-07T06:00:00Z',
          },
        ]}
      />,
    );

    expect(screen.getByText('$1,795.00')).toBeInTheDocument();
    expect(screen.getByText('PROVIDER_CHANGED')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Export CSV/i })).toHaveAttribute(
      'href',
      '/api/v1/metrics/export?format=csv',
    );
  });
});
