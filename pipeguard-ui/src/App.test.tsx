import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { App } from './App';

function mockApiFetch(overrides: Record<string, unknown> = {}) {
  const defaults: Record<string, unknown> = {
    '/api/v1/events': { items: [], total: 0 },
    '/api/v1/metrics/summary': {
      saved_compute_usd: 42.5,
      simulated_saved_usd: 0,
      total_ai_cost_usd: 0.04,
      zero_output_token_ratio_pct: 100,
      sla_breaches_prevented: 2,
      verified_prs_opened: 1,
      escalated_to_human_count: 0,
      avg_decision_latency_ms: 175,
      pending_approvals_count: 0,
    },
    '/api/v1/autonomy': { mode: 'COPILOT', confidence_threshold: 0.85 },
    '/api/v1/providers': {
      decision_provider: 'gemini-decision-1',
      repair_provider: 'openrouter:meta/muse-spark-open',
      local_only_code: false,
      available_repair_providers: [
        {
          id: 'openrouter:meta/muse-spark-open',
          model: 'meta/muse-spark-open',
          local_only_code: false,
          active: true,
        },
        {
          id: 'local:muse-glimmer',
          model: 'muse-glimmer',
          local_only_code: true,
          active: false,
        },
      ],
    },
    '/api/v1/patches': { items: [] },
    '/api/v1/policies': { items: [], policy_version_sha: 'sha256:test' },
    '/api/v1/integrations': {
      items: [{ provider: 'airflow', name: 'Apache Airflow', status: 'CONNECTED' }],
    },
    '/api/v1/shadow-report': {
      window_days: 14,
      total_decisions_evaluated: 12,
      projected_savings_usd: 185.0,
      would_defer_count: 8,
      would_downgrade_count: 1,
      verified_prs_count: 3,
      human_escalation_rate_pct: 8.3,
    },
    '/api/v1/audit-logs': { items: [] },
    ...overrides,
  };

  return vi.fn().mockImplementation(async (input: string) => {
    const key = Object.keys(defaults).find((k) => input.startsWith(k));
    const body = key ? defaults[key] : {};
    return {
      ok: true,
      json: async () => body,
    };
  });
}

describe('App Control Tower integration', () => {
  beforeEach(() => {
    vi.stubGlobal('WebSocket', undefined);
    vi.stubGlobal('fetch', mockApiFetch());
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('hydrates telemetry, navigates all 3 views and toggles PolicyDrawer via P and Escape', async () => {
    render(<App />);

    expect(await screen.findByText('$42.50')).toBeInTheDocument();
    expect(screen.getByText('PipeGuard')).toBeInTheDocument();
    expect(screen.getByText('pip install pipeguard-airflow')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Gölge ve denetim' }));
    expect(screen.getByText('Gölge mod raporu ve denetim günlüğü')).toBeInTheDocument();
    expect(screen.getByText('$185.00')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Bağlantılar ve modeller' }));
    expect(screen.getByText('Onarım modeli (RepairProvider)')).toBeInTheDocument();
    expect(screen.getByText('local:muse-glimmer')).toBeInTheDocument();

    fireEvent.keyDown(window, { key: 'p' });
    expect(screen.getByRole('dialog', { name: 'YAML politika kuralı' })).toBeInTheDocument();

    fireEvent.keyDown(window, { key: 'Escape' });
    expect(screen.queryByRole('dialog', { name: 'YAML politika kuralı' })).not.toBeInTheDocument();
  });

  it('keeps default providers intact if /api/v1/providers returns a partial payload', async () => {
    vi.stubGlobal('fetch', mockApiFetch({ '/api/v1/providers': { unexpected: true } }));

    render(<App />);
    await waitFor(() => expect(screen.getByText('$42.50')).toBeInTheDocument());

    fireEvent.click(screen.getByRole('button', { name: 'Bağlantılar ve modeller' }));
    expect(screen.getByText('local:muse-glimmer')).toBeInTheDocument();
  });
});
