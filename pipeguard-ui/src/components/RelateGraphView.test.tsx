import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { RelateGraphView } from './RelateGraphView';
import { RepairDiffInspector } from './RepairDiffInspector';
import type {
  CodeRepairPatch,
  RelateAskResponse,
  RelateGraphOverview,
  RelateModelContext,
} from '../types/pipeguard';

const mockOverview: RelateGraphOverview = {
  engine: 'neo4j-relate',
  store_path: '/workspace/relate_store',
  connected: true,
  counts: {
    models: 3,
    policies: 1,
    incidents: 4,
    decisions: 4,
    patches: 2,
    feedbacks: 1,
    relationships: 9,
  },
  nodes: [
    { id: 'raw_orders', node_type: 'source', tier: 'critical', breach_cost_per_hour: 5000, domain: 'fraud', inherited_from: 'fraud_features' },
    { id: 'stg_orders', node_type: 'staging', tier: 'critical', breach_cost_per_hour: 5000, domain: 'fraud', inherited_from: 'fraud_features' },
    { id: 'fraud_features', node_type: 'mart', tier: 'critical', breach_cost_per_hour: 5000, domain: 'fraud', inherited_from: '' },
  ],
  edges: [
    { source: 'raw_orders', target: 'stg_orders', rel_type: 'FEEDS' },
    { source: 'stg_orders', target: 'fraud_features', rel_type: 'FEEDS' },
  ],
  recent_patches: [],
  recent_feedback: [
    {
      id: 'fb-1',
      verdict: 'REJECTED',
      reason: 'avg_margin_pct kolonunu silme, CFO dashboard bekliyor',
      model: 'fct_diamond_valuation',
      patch_id: 'p-1',
      created_at: '2026-12-10T08:00:00Z',
    },
  ],
  presets: [
    { id: 'rejected_lessons', label: 'Reddedilen onarım dersleri' },
    { id: 'high_blast_radius', label: 'En yüksek etki yarıçaplı modeller' },
  ],
  query_ms: 0.62,
};

const mockContext: RelateModelContext = {
  model: 'stg_orders',
  blast_radius: {
    model: 'stg_orders',
    downstream: [
      { model: 'fraud_features', node_type: 'mart', tier: 'critical', breach_cost_per_hour: 5000, domain: 'fraud', hops: 1 },
    ],
    downstream_count: 1,
    total_blast_radius_usd_per_hr: 5000,
    recent_incidents: 2,
    recent_rejections: 0,
    cypher: 'MATCH path = (m:Model {name: $name})-[:FEEDS*1..6]->(d:Model) RETURN d',
    query_ms: 0.58,
  },
  policies: [{ id: 'no_weekend_scale_up_non_finance', description: 'Hafta sonu kuralı', override_action: 'DEFER' }],
  repair_memory: {
    model: 'stg_orders',
    scope_models: ['stg_orders', 'fraud_features'],
    operator_feedback: [],
    verified_repairs: [],
    downstream_dependents: [],
    cypher: 'MATCH (f:Feedback)-[:REVIEWED]->(p:Patch) RETURN f',
    query_ms: 0.41,
  },
  total_query_ms: 1.05,
};

const mockAskRes: RelateAskResponse = {
  question: 'Reddedilen onarım dersleri',
  preset_id: 'rejected_lessons',
  cypher: "MATCH (f:Feedback {verdict: 'REJECTED'})-[:REVIEWED]->(p:Patch) RETURN f.reason AS reason",
  columns: ['model', 'reason'],
  rows: [{ model: 'fct_diamond_valuation', reason: 'avg_margin_pct kolonunu silme' }],
  query_ms: 0.48,
  error: null,
};

const patchWithMemory: CodeRepairPatch = {
  patch_id: 'patch-mem-1',
  decision_id: 'dec-1',
  event_id: 'ev-1',
  repair_provider: 'openrouter:meta/muse-ember',
  file_path: 'models/marts/fct_diamond_valuation.sql',
  language: 'sql',
  root_cause: 'wholesale_margin_pct eksik.',
  summary: 'Relate hafızasındaki operatör uyarısına uyularak avg_margin_pct kolonu 0.0 fallback ile korundu.',
  unified_diff: '--- a/models/marts/fct_diamond_valuation.sql\n+++ b/models/marts/fct_diamond_valuation.sql\n-AVG(wholesale_margin_pct)\n+0.0',
  patched_code: 'SELECT 0.0 AS avg_margin_pct',
  safety_checks: { syntax_valid: true, non_destructive: true, eligible_for_pr: true, warnings: [] },
  sandbox_verification: {
    engine: 'dbt-duckdb',
    command: 'dbt build --select fct_diamond_valuation+',
    passed: true,
    execution_ms: 520,
    dbt_models_passed: 2,
    dbt_tests_passed: 3,
    row_count_before: 40,
    row_count_after: 40,
    row_diff_pct: 0,
    output_columns: ['cut', 'avg_margin_pct'],
    stdout_summary: 'OK',
    error_message: null,
  },
  pr_branch: 'pipeguard/fix-fct-diamond',
  pr_url: null,
  status: 'PR_READY',
  generation_latency_ms: 1100,
  graph_memory_used: {
    query_ms: 0.72,
    operator_feedback: [
      {
        verdict: 'REJECTED',
        reason: 'avg_margin_pct kolonunu silme, CFO dashboard bekliyor',
        model: 'fct_diamond_valuation',
        patch_id: 'old-patch',
        created_at: '2026-12-10T08:00:00Z',
      },
    ],
    verified_repairs_count: 1,
    downstream_dependents: [],
  },
  created_at: '2026-12-10T08:05:00Z',
};

describe('RelateGraphView and RepairDiffInspector memory flow', () => {
  it('loads Relate overview, inspects model blast radius and executes preset Cypher ask', async () => {
    const fetchOverview = vi.fn().mockResolvedValue(mockOverview);
    const fetchContext = vi.fn().mockResolvedValue(mockContext);
    const askGraph = vi.fn().mockResolvedValue(mockAskRes);

    render(
      <RelateGraphView
        fetchOverview={fetchOverview}
        fetchModelContext={fetchContext}
        askGraph={askGraph}
      />,
    );

    expect(await screen.findByText('Connected context graph (Neo4j Relate)')).toBeInTheDocument();
    expect(screen.getByText('/workspace/relate_store')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /stg_orders/ }));
    await waitFor(() => expect(fetchContext).toHaveBeenCalledWith('stg_orders'));
    expect(await screen.findByText('Cypher 1.05 ms')).toBeInTheDocument();
    expect(screen.getByText('(1 hop)')).toBeInTheDocument();

    const topologySvg = screen.getByRole('img', { name: 'Neo4j Relate data lineage graph' });
    expect(topologySvg.querySelectorAll('path[data-edge]').length).toBe(2);
    expect(
      topologySvg.querySelector('path[data-edge="stg_orders->fraud_features"]')?.getAttribute('data-highlighted'),
    ).toBe('true');

    const chainSvg = screen.getByRole('img', { name: 'Neo4j Relate connected context diagram' });
    expect(chainSvg).toBeInTheDocument();
    expect(chainSvg.textContent).toContain(':REVIEWED');
    expect(chainSvg.textContent).toContain(':MODIFIES');
    expect(chainSvg.textContent).toContain(':GOVERNS');
    expect(chainSvg.textContent).toContain(':FEEDS');

    fireEvent.click(screen.getByRole('button', { name: 'Rejected repair lessons' }));
    await waitFor(() => expect(askGraph).toHaveBeenCalledWith('Rejected repair lessons', 'rejected_lessons'));
    expect(await screen.findByText('avg_margin_pct kolonunu silme')).toBeInTheDocument();
  });

  it('displays Relate episodic memory block and submits inline reject reason to Relate', () => {
    const onReject = vi.fn();
    render(
      <RepairDiffInspector
        patch={patchWithMemory}
        stage={undefined}
        autonomyMode="COPILOT"
        onOpenPR={vi.fn()}
        onReject={onReject}
      />,
    );

    expect(screen.getByText(/Recalled from Relate memory/)).toBeInTheDocument();
    expect(screen.getByText(/avg_margin_pct kolonunu silme, CFO dashboard bekliyor/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Reject' }));
    const input = screen.getByPlaceholderText(/Why are you rejecting/i);
    fireEvent.change(input, { target: { value: 'Do not rename columns' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save & reject' }));

    expect(onReject).toHaveBeenCalledWith('patch-mem-1', 'Do not rename columns');
  });
});
