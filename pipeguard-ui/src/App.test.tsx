import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { App } from './App';
import { I18nProvider } from './i18n';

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
    '/api/v1/graph/overview': {
      engine: 'neo4j-relate',
      store_path: ':memory:',
      connected: true,
      counts: {
        models: 2,
        policies: 1,
        incidents: 0,
        decisions: 0,
        patches: 0,
        feedbacks: 0,
        relationships: 1,
      },
      nodes: [
        {
          id: 'stg_orders',
          node_type: 'staging',
          tier: 'critical',
          breach_cost_per_hour: 5000,
          domain: 'fraud',
          inherited_from: 'fraud_features',
        },
        {
          id: 'fraud_features',
          node_type: 'mart',
          tier: 'critical',
          breach_cost_per_hour: 5000,
          domain: 'fraud',
          inherited_from: '',
        },
      ],
      edges: [{ source: 'stg_orders', target: 'fraud_features', rel_type: 'FEEDS' }],
      recent_patches: [],
      recent_feedback: [],
      presets: [{ id: 'rejected_lessons', label: 'Reddedilen onarım dersleri' }],
      query_ms: 0.45,
    },
    '/api/v1/graph/context/': {
      model: 'stg_orders',
      blast_radius: {
        model: 'stg_orders',
        downstream: [
          {
            model: 'fraud_features',
            node_type: 'mart',
            tier: 'critical',
            breach_cost_per_hour: 5000,
            domain: 'fraud',
            hops: 1,
          },
        ],
        downstream_count: 1,
        total_blast_radius_usd_per_hr: 5000,
        recent_incidents: 0,
        recent_rejections: 0,
        cypher: 'MATCH (m:Model) RETURN m',
        query_ms: 0.52,
      },
      policies: [],
      repair_memory: {
        model: 'stg_orders',
        scope_models: ['stg_orders', 'fraud_features'],
        operator_feedback: [],
        verified_repairs: [],
        downstream_dependents: [],
        cypher: 'MATCH (f:Feedback) RETURN f',
        query_ms: 0.31,
      },
      total_query_ms: 0.83,
    },
    '/api/v1/locale': { locale: 'en' },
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
    window.localStorage?.clear?.();
    vi.stubGlobal('WebSocket', undefined);
    vi.stubGlobal('fetch', mockApiFetch());
  });

  afterEach(() => {
    window.localStorage?.clear?.();
    vi.unstubAllGlobals();
  });

  it('hydrates telemetry in EN, navigates all 4 views, switches to TR and toggles PolicyDrawer', async () => {
    const fetchMock = mockApiFetch();
    vi.stubGlobal('fetch', fetchMock);

    render(
      <I18nProvider defaultLocale="en">
        <App />
      </I18nProvider>,
    );

    expect(await screen.findByText('$42.50')).toBeInTheDocument();
    expect(screen.getByText('PipeGuard')).toBeInTheDocument();
    expect(screen.getByText('pip install pipeguard-airflow')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Connected graph' }));
    expect(await screen.findByText('Connected context graph (Neo4j Relate)')).toBeInTheDocument();
    expect(await screen.findByText('Cypher 0.83 ms')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Shadow & audit' }));
    expect(screen.getByText('Shadow mode report & audit log')).toBeInTheDocument();
    expect(screen.getByText('$185.00')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Integrations & models' }));
    expect(screen.getByText('Repair model (RepairProvider)')).toBeInTheDocument();
    expect(screen.getByText('local:muse-glimmer')).toBeInTheDocument();

    fireEvent.keyDown(window, { key: 'p' });
    expect(screen.getByRole('dialog', { name: 'YAML policy rule' })).toBeInTheDocument();

    fireEvent.keyDown(window, { key: 'Escape' });
    expect(screen.queryByRole('dialog', { name: 'YAML policy rule' })).not.toBeInTheDocument();

    // Switch live from EN -> TR and verify backend locale sync
    fireEvent.click(screen.getByRole('radio', { name: 'TR' }));
    expect(screen.getByText('Onarım modeli (RepairProvider)')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Yeni kural' })).toBeInTheDocument();
    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        '/api/v1/locale',
        expect.objectContaining({
          method: 'PUT',
          body: JSON.stringify({ locale: 'tr' }),
        }),
      ),
    );
  });

  it('renders Integrations & models safely without hardcoded models on partial /api/v1/providers payload', async () => {
    vi.stubGlobal('fetch', mockApiFetch({ '/api/v1/providers': { unexpected: true } }));

    render(
      <I18nProvider defaultLocale="en">
        <App />
      </I18nProvider>,
    );
    await waitFor(() => expect(screen.getByText('$42.50')).toBeInTheDocument());

    fireEvent.click(screen.getByRole('button', { name: 'Integrations & models' }));
    expect(screen.getByText('Repair model (RepairProvider)')).toBeInTheDocument();
    expect(screen.queryByText(/muse-/i)).not.toBeInTheDocument();
  });
});
