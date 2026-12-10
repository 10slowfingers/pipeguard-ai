import { ArrowRight, Database, Search } from 'lucide-react';
import { useEffect, useState } from 'react';
import type {
  RelateAskResponse,
  RelateGraphNode,
  RelateGraphOverview,
  RelateModelContext,
} from '../types/pipeguard';

interface RelateGraphViewProps {
  fetchOverview: () => Promise<RelateGraphOverview>;
  fetchModelContext: (modelName: string) => Promise<RelateModelContext>;
  askGraph: (question: string, presetId?: string) => Promise<RelateAskResponse>;
}

const LAYER_ORDER: Array<{ key: string; label: string }> = [
  { key: 'source', label: 'Kaynaklar' },
  { key: 'staging', label: 'Ara modeller (Staging)' },
  { key: 'mart', label: 'Mart tabloları' },
];

export function RelateGraphView({
  fetchOverview,
  fetchModelContext,
  askGraph,
}: RelateGraphViewProps) {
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

  const nodesByLayer = (layer: string): RelateGraphNode[] =>
    (overview?.nodes ?? []).filter((n) => n.node_type === layer);

  return (
    <div className="min-h-0 flex-1 overflow-y-auto bg-canvas p-6">
      <div className="mx-auto max-w-6xl space-y-6">
        <div className="flex flex-wrap items-baseline justify-between gap-4 border-b border-line-subtle pb-4">
          <div className="space-y-1">
            <h1 className="text-[15px] font-semibold tracking-[-0.015em] text-ink-primary">
              Bağlı bağlam grafı (Neo4j Relate)
            </h1>
            <p className="text-[13px] text-ink-secondary">
              Süreç içi gömülü Cypher motoru — çok adımlı etki yarıçapı ve operatör geri bildirim hafızası.
            </p>
          </div>

          {overview && (
            <div className="flex flex-wrap items-center gap-4 font-mono text-[12px] tabular-nums text-ink-secondary">
              <span className="inline-flex items-center gap-1.5 text-signal-positiveInk">
                <Database className="h-3.5 w-3.5" strokeWidth={1.5} />
                <span>{overview.store_path}</span>
              </span>
              <span>{overview.counts.models} model</span>
              <span>{overview.counts.relationships} ilişki</span>
              <span>{overview.counts.patches} yama</span>
              <span>{overview.counts.feedbacks} geri bildirim</span>
              <span className="text-ink-muted">{overview.query_ms.toFixed(2)} ms</span>
            </div>
          )}
        </div>

        <div className="grid gap-5 lg:grid-cols-[1.25fr_1fr]">
          <section className="space-y-4 rounded-xl border border-line-subtle bg-surface p-5">
            <div className="flex items-baseline justify-between">
              <h2 className="text-[13px] font-medium text-ink-primary">Model ve veri soyu topolojisi</h2>
              <span className="font-mono text-[11px] text-ink-muted">
                Etki yarıçapını incelemek için bir model seçin
              </span>
            </div>

            <div className="grid gap-3 md:grid-cols-3">
              {LAYER_ORDER.map(({ key, label }) => {
                const layerNodes = nodesByLayer(key);
                return (
                  <div key={key} className="space-y-2 rounded-lg border border-line-subtle bg-code p-3">
                    <p className="text-[12px] font-medium text-ink-muted">{label}</p>
                    <div className="space-y-1.5">
                      {layerNodes.length === 0 ? (
                        <p className="text-[12px] text-ink-muted">—</p>
                      ) : (
                        layerNodes.map((node) => {
                          const active = selectedModel === node.id;
                          return (
                            <button
                              key={node.id}
                              type="button"
                              onClick={() => setSelectedModel(node.id)}
                              className={`flex w-full flex-col gap-0.5 rounded-md border px-2.5 py-2 text-left transition-colors ${
                                active
                                  ? 'border-line-focus bg-elevated text-ink-primary'
                                  : 'border-line-subtle bg-surface text-ink-secondary hover:border-line-default hover:text-ink-primary'
                              }`}
                            >
                              <span className="truncate font-mono text-[12px] font-medium">{node.id}</span>
                              <span className="font-mono text-[11px] tabular-nums text-ink-muted">
                                {node.tier} · ${node.breach_cost_per_hour.toLocaleString('en-US')}/sa
                              </span>
                            </button>
                          );
                        })
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </section>

          <section className="space-y-4 rounded-xl border border-line-subtle bg-surface p-5">
            {context ? (
              <>
                <div className="flex items-baseline justify-between gap-2 border-b border-line-subtle pb-3">
                  <div>
                    <h2 className="font-mono text-[14px] font-medium text-ink-primary">{context.model}</h2>
                    <p className="font-mono text-[12px] tabular-nums text-ink-secondary">
                      {context.blast_radius.downstream_count} downstream · toplam{' '}
                      <span className="text-signal-attentionInk">
                        ${context.blast_radius.total_blast_radius_usd_per_hr.toLocaleString('en-US')}/sa
                      </span>{' '}
                      risk
                    </p>
                  </div>
                  <span className="font-mono text-[11px] tabular-nums text-ink-muted">
                    Cypher {context.total_query_ms.toFixed(2)} ms
                  </span>
                </div>

                <div className="space-y-2">
                  <h3 className="text-[12px] font-medium text-ink-muted">Etki yarıçapı (Blast Radius)</h3>
                  {context.blast_radius.downstream.length === 0 ? (
                    <p className="text-[12px] text-ink-muted">
                      Bu model uç (mart) düğümüdür; downstream bağımlılığı yoktur.
                    </p>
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
                            <span className="text-ink-muted">({d.hops} adım)</span>
                          </span>
                          <span className="tabular-nums text-ink-secondary">
                            {d.tier} · ${d.breach_cost_per_hour.toLocaleString('en-US')}/sa
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div className="space-y-2">
                  <h3 className="text-[12px] font-medium text-ink-muted">
                    Operatör graf hafızası ({context.repair_memory.operator_feedback.length})
                  </h3>
                  {context.repair_memory.operator_feedback.length === 0 ? (
                    <p className="text-[12px] text-ink-muted">
                      Bu model veya komşularında kayıtlı operatör geri bildirimi henüz yok.
                    </p>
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
                    <h3 className="text-[12px] font-medium text-ink-muted">Bağlı YAML politikaları</h3>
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
              <p className="text-[13px] text-ink-muted">Bağlam yükleniyor...</p>
            )}
          </section>
        </div>

        <section className="space-y-4 rounded-xl border border-line-subtle bg-surface p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-[13px] font-medium text-ink-primary">
              Cypher ve doğal dil graf sorgusu
            </h2>
            <div className="flex flex-wrap gap-2">
              {(overview?.presets ?? []).map((preset) => (
                <button
                  key={preset.id}
                  type="button"
                  onClick={() => {
                    setQuestion(preset.label);
                    void handleAsk(preset.label, preset.id);
                  }}
                  className="h-7 rounded-md border border-line-default bg-code px-2.5 text-[12px] text-ink-secondary transition-colors hover:border-line-focus hover:text-ink-primary"
                >
                  {preset.label}
                </button>
              ))}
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
                placeholder="Doğal dil soru veya salt-okunur Cypher yazın (ör. MATCH (m:Model) RETURN m.name LIMIT 10)"
                className="h-9 w-full rounded-lg border border-line-default bg-code pl-9 pr-3 font-mono text-[12px] text-ink-primary placeholder:text-ink-muted focus:border-line-focus focus:outline-none"
              />
            </div>
            <button
              type="submit"
              disabled={loadingAsk}
              className="h-9 rounded-lg bg-ink-primary px-4 text-[13px] font-medium text-canvas transition-colors hover:bg-ink-primary/90 disabled:opacity-50"
            >
              {loadingAsk ? 'Çalışıyor...' : 'Sorgula'}
            </button>
          </form>

          {askResult && (
            <div className="space-y-3">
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
                <p className="text-[12px] text-ink-muted">Sorgu eşleşen kayıt döndürmedi.</p>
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
