import { ArrowRight, Database, Search } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import { translatePresetLabel, useI18n } from '../i18n';
import type {
  RelateAskResponse,
  RelateGraphOverview,
  RelateModelContext,
} from '../types/pipeguard';
import { RelateContextChain, RelateTopologyGraph } from './RelateGraphCanvas';

interface RelateGraphViewProps {
  fetchOverview: () => Promise<RelateGraphOverview>;
  fetchModelContext: (modelName: string) => Promise<RelateModelContext>;
  askGraph: (question: string, presetId?: string) => Promise<RelateAskResponse>;
}

export function RelateGraphView({
  fetchOverview,
  fetchModelContext,
  askGraph,
}: RelateGraphViewProps) {
  const { t } = useI18n();
  const [overview, setOverview] = useState<RelateGraphOverview | null>(null);
  const [selectedModel, setSelectedModel] = useState<string | null>(null);
  const [context, setContext] = useState<RelateModelContext | null>(null);
  const [question, setQuestion] = useState('');
  const [askResult, setAskResult] = useState<RelateAskResponse | null>(null);
  const [loadingAsk, setLoadingAsk] = useState(false);

  useEffect(() => {
    let cancelled = false;
    fetchOverview()
      .then((data) => {
        if (cancelled) return;
        setOverview(data);
        const firstStaging = data.nodes.find((n) => n.node_type === 'staging') ?? data.nodes[0];
        if (firstStaging) {
          setSelectedModel(firstStaging.id);
        }
      })
      .catch(() => {
        // Keep empty state cleanly
      });
    return () => {
      cancelled = true;
    };
  }, [fetchOverview]);

  useEffect(() => {
    if (!selectedModel) return;
    let cancelled = false;
    fetchModelContext(selectedModel)
      .then((ctx) => {
        if (!cancelled) setContext(ctx);
      })
      .catch(() => {
        if (!cancelled) setContext(null);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedModel, fetchModelContext]);

  const handleAsk = async (q: string, presetId?: string) => {
    setLoadingAsk(true);
    try {
      const res = await askGraph(q, presetId);
      setAskResult(res);
    } finally {
      setLoadingAsk(false);
    }
  };

  const blastRadiusModels = useMemo(
    () => new Set((context?.blast_radius.downstream ?? []).map((d) => d.model)),
    [context],
  );

  const feedbackModels = useMemo(() => {
    const models = new Set<string>();
    for (const fb of overview?.recent_feedback ?? []) {
      if (fb.model) models.add(fb.model);
    }
    for (const fb of context?.repair_memory.operator_feedback ?? []) {
      if (fb.model) models.add(fb.model);
    }
    return models;
  }, [overview, context]);

  const perHour = t('cost.perHour');

  return (
    <div className="min-h-0 flex-1 overflow-y-auto bg-canvas p-6">
      <div className="mx-auto max-w-6xl space-y-6">
        <div className="flex flex-wrap items-baseline justify-between gap-4 border-b border-line-subtle pb-4">
          <div className="space-y-1">
            <h1 className="text-[15px] font-semibold tracking-[-0.015em] text-ink-primary">
              {t('graph.title')}
            </h1>
            <p className="text-[13px] text-ink-secondary">{t('graph.subtitle')}</p>
          </div>

          {overview && (
            <div className="flex flex-wrap items-center gap-4 font-mono text-[12px] tabular-nums text-ink-secondary">
              <span className="inline-flex items-center gap-1.5 text-signal-positiveInk">
                <Database className="h-3.5 w-3.5" strokeWidth={1.5} />
                <span>{overview.store_path}</span>
              </span>
              <span>{t('graph.modelsCount', { count: overview.counts.models })}</span>
              <span>{t('graph.relsCount', { count: overview.counts.relationships })}</span>
              <span>{t('graph.patchesCount', { count: overview.counts.patches })}</span>
              <span>{t('graph.feedbacksCount', { count: overview.counts.feedbacks })}</span>
              <span className="text-ink-muted">{overview.query_ms.toFixed(2)} ms</span>
            </div>
          )}
        </div>

        <div className="grid gap-5 lg:grid-cols-[1.35fr_1fr]">
          <section className="space-y-3 rounded-xl border border-line-subtle bg-surface p-5">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h2 className="text-[13px] font-medium text-ink-primary">
                {t('graph.topologyTitle')}
              </h2>
              <div className="flex flex-wrap items-center gap-3 font-mono text-[11px] text-ink-muted">
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2 w-2 rounded-full bg-signal-positive" />
                  <span>{t('graph.legendSelected')}</span>
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-0.5 w-3 bg-signal-attention" />
                  <span>{t('graph.legendBlast')}</span>
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-2 w-2 rounded-full bg-signal-attention" />
                  <span>{t('graph.legendMemory')}</span>
                </span>
              </div>
            </div>

            <RelateTopologyGraph
              nodes={overview?.nodes ?? []}
              edges={overview?.edges ?? []}
              selectedModel={selectedModel}
              blastRadiusModels={blastRadiusModels}
              feedbackModels={feedbackModels}
              onSelectModel={setSelectedModel}
            />
          </section>

          <section className="space-y-4 rounded-xl border border-line-subtle bg-surface p-5">
            {context ? (
              <>
                <div className="flex items-baseline justify-between gap-2 border-b border-line-subtle pb-3">
                  <div>
                    <h2 className="font-mono text-[14px] font-medium text-ink-primary">
                      {context.model}
                    </h2>
                    <p className="font-mono text-[12px] tabular-nums text-ink-secondary">
                      {context.blast_radius.downstream_count} downstream ·{' '}
                      <span className="text-signal-attentionInk">
                        ${context.blast_radius.total_blast_radius_usd_per_hr.toLocaleString('en-US')}
                        {perHour}
                      </span>{' '}
                      {t('graph.riskSuffix')}
                    </p>
                  </div>
                  <span className="font-mono text-[11px] tabular-nums text-ink-muted">
                    Cypher {context.total_query_ms.toFixed(2)} ms
                  </span>
                </div>

                <div className="space-y-2">
                  <h3 className="text-[12px] font-medium text-ink-muted">{t('graph.chainTitle')}</h3>
                  <RelateContextChain context={context} />
                </div>

                <div className="space-y-2">
                  <h3 className="text-[12px] font-medium text-ink-muted">{t('graph.blastHeading')}</h3>
                  {context.blast_radius.downstream.length === 0 ? (
                    <p className="text-[12px] text-ink-muted">{t('graph.leafModel')}</p>
                  ) : (
                    <div className="space-y-1.5">
                      {context.blast_radius.downstream.map((d) => (
                        <div
                          key={d.model}
                          className="flex items-center justify-between rounded-lg border border-line-subtle bg-code px-3 py-2 font-mono text-[12px]"
                        >
                          <span className="inline-flex items-center gap-1.5 text-ink-primary">
                            <ArrowRight className="h-3.5 w-3.5 text-ink-muted" strokeWidth={1.5} />
                            <span>{d.model}</span>
                            <span className="text-ink-muted">
                              {t('graph.hops', { hops: d.hops })}
                            </span>
                          </span>
                          <span className="tabular-nums text-ink-secondary">
                            {d.tier} · ${d.breach_cost_per_hour.toLocaleString('en-US')}
                            {perHour}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div className="space-y-2">
                  <h3 className="text-[12px] font-medium text-ink-muted">
                    {t('graph.memoryHeading', {
                      count: context.repair_memory.operator_feedback.length,
                    })}
                  </h3>
                  {context.repair_memory.operator_feedback.length === 0 ? (
                    <p className="text-[12px] text-ink-muted">{t('graph.noMemory')}</p>
                  ) : (
                    <div className="space-y-1.5">
                      {context.repair_memory.operator_feedback.map((fb, idx) => (
                        <div
                          key={`${fb.patch_id}-${idx}`}
                          className="rounded-lg border border-line-subtle bg-code px-3 py-2 text-[12px]"
                        >
                          <p className="font-mono text-[11px] text-signal-attentionInk">
                            {fb.verdict} · {fb.model}
                          </p>
                          <p className="mt-0.5 text-ink-primary">{fb.reason}</p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {context.policies.length > 0 && (
                  <div className="space-y-1.5">
                    <h3 className="text-[12px] font-medium text-ink-muted">
                      {t('graph.policiesHeading')}
                    </h3>
                    {context.policies.map((p) => (
                      <div
                        key={p.id}
                        className="rounded-lg border border-line-subtle bg-code px-3 py-2 font-mono text-[12px] text-ink-secondary"
                      >
                        {p.id} → {p.override_action}
                      </div>
                    ))}
                  </div>
                )}
              </>
            ) : (
              <p className="text-[13px] text-ink-muted">{t('graph.loadingContext')}</p>
            )}
          </section>
        </div>

        <section className="space-y-4 rounded-xl border border-line-subtle bg-surface p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-[13px] font-medium text-ink-primary">{t('graph.askHeading')}</h2>
            <div className="flex flex-wrap gap-2">
              {(overview?.presets ?? []).map((preset) => {
                const label = translatePresetLabel(t, preset.id, preset.label);
                return (
                  <button
                    key={preset.id}
                    type="button"
                    onClick={() => {
                      setQuestion(label);
                      void handleAsk(label, preset.id);
                    }}
                    className="h-7 rounded-md border border-line-default bg-code px-2.5 text-[12px] text-ink-secondary transition-colors hover:border-line-focus hover:text-ink-primary"
                  >
                    {label}
                  </button>
                );
              })}
            </div>
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              void handleAsk(question);
            }}
            className="flex gap-2"
          >
            <div className="relative flex-1">
              <Search
                className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-ink-muted"
                strokeWidth={1.5}
              />
              <input
                type="text"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder={t('graph.askPlaceholder')}
                className="h-9 w-full rounded-lg border border-line-default bg-code pl-9 pr-3 font-mono text-[12px] text-ink-primary placeholder:text-ink-muted focus:border-line-focus focus:outline-none"
              />
            </div>
            <button
              type="submit"
              disabled={loadingAsk}
              className="h-9 rounded-lg bg-ink-primary px-4 text-[13px] font-medium text-canvas transition-[colors,transform] duration-150 hover:bg-ink-primary/90 active:scale-[0.98] disabled:opacity-50"
            >
              {loadingAsk ? t('graph.running') : t('graph.queryBtn')}
            </button>
          </form>

          {askResult && (
            <div className="pg-animate-bar space-y-3">
              <div className="flex items-center justify-between gap-2 rounded-lg border border-line-subtle bg-code px-3 py-2 font-mono text-[11px] text-ink-secondary">
                <code className="truncate">{askResult.cypher}</code>
                <span className="shrink-0 tabular-nums text-ink-muted">
                  {askResult.query_ms.toFixed(2)} ms
                </span>
              </div>

              {askResult.error ? (
                <p className="rounded-lg border border-signal-danger/35 bg-signal-danger/10 px-3 py-2 text-[12px] text-signal-dangerInk">
                  {askResult.error}
                </p>
              ) : askResult.rows.length === 0 ? (
                <p className="text-[12px] text-ink-muted">{t('graph.noRows')}</p>
              ) : (
                <div className="overflow-x-auto rounded-lg border border-line-subtle bg-code">
                  <table className="w-full text-left font-mono text-[12px]">
                    <thead>
                      <tr className="border-b border-line-subtle text-ink-muted">
                        {askResult.columns.map((col) => (
                          <th key={col} className="px-3 py-2 font-medium">
                            {col}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {askResult.rows.map((row, rIdx) => (
                        <tr
                          key={rIdx}
                          className="border-b border-line-subtle text-ink-secondary last:border-b-0"
                        >
                          {askResult.columns.map((col) => (
                            <td key={col} className="px-3 py-2 text-ink-primary">
                              {String(row[col] ?? '—')}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
