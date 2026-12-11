import { Database, Shield } from 'lucide-react';
import { useI18n } from '../i18n';
import type { EventDecisionRecord, LineageGraph, RelateModelContext } from '../types/pipeguard';
import { LineageBreadcrumb } from './LineageBreadcrumb';

interface CostFormulaInspectorProps {
  record: EventDecisionRecord;
  confidenceThreshold: number;
  lineage: LineageGraph | null;
  modelContext?: RelateModelContext | null;
  onApprove: (decisionId: string) => void;
  onReject: (decisionId: string) => void;
}

const ACTION_LABEL: Record<string, string> = {
  RUN_NOW: 'Run now',
  DEFER: 'Defer',
  DOWNGRADE: 'Downgrade',
  SCALE_UP: 'Scale up',
};

function fmtMoney(val: number): string {
  return `$${val.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

export function CostFormulaInspector({
  record,
  confidenceThreshold,
  lineage,
  modelContext = null,
  onApprove,
  onReject,
}: CostFormulaInspectorProps) {
  const { t } = useI18n();
  const { event, decision } = record;
  const rows = [...decision.cost_breakdown].sort(
    (a, b) => a.total_expected_cost_usd - b.total_expected_cost_usd,
  );
  const maxCost = Math.max(...rows.map((r) => r.total_expected_cost_usd), 1);
  const confPct = Math.round(decision.confidence * 100);
  const thresholdPct = Math.round(confidenceThreshold * 100);
  const aboveThreshold = decision.confidence >= confidenceThreshold;
  const modelTitle = event.dbt_model ?? event.task_id;
  const policyShortSha = decision.policy_version_sha.replace('sha256:', '').slice(0, 8);

  return (
    <div className="flex min-h-0 flex-1 flex-col justify-between overflow-y-auto bg-surface p-5">
      <div className="space-y-5">
        <div className="flex items-start justify-between gap-4 border-b border-line-subtle pb-4">
          <div className="min-w-0 space-y-1">
            <h2 className="truncate font-mono text-[14px] font-medium text-ink-primary">
              {modelTitle}
            </h2>
            <p className="font-mono text-[12px] text-ink-secondary tabular-nums">
              {event.sla.business_criticality} · ${event.sla.breach_cost_per_hour.toLocaleString('en-US')}
              {t('cost.perHour')}
              {event.sla.sla_clock_utc ? ` · SLA ${event.sla.sla_clock_utc}` : ''}
            </p>
          </div>

          {decision.execution_status === 'PENDING_APPROVAL' && (
            <div className="flex shrink-0 items-center gap-2">
              <button
                type="button"
                onClick={() => onReject(decision.decision_id)}
                className="h-8 rounded-lg border border-line-default bg-transparent px-3 text-[13px] text-ink-secondary transition-[colors,transform] duration-150 hover:border-line-focus hover:text-ink-primary active:scale-[0.98]"
              >
                {t('cost.reject')}
              </button>
              <button
                type="button"
                onClick={() => onApprove(decision.decision_id)}
                className="h-8 rounded-lg bg-ink-primary px-3 text-[13px] font-medium text-canvas transition-[colors,transform] duration-150 hover:bg-ink-primary/90 active:scale-[0.98]"
              >
                {t('cost.approve')}
              </button>
            </div>
          )}
        </div>

        {decision.policy_override && (
          <div className="flex items-start gap-2.5 rounded-lg border border-signal-attention/30 bg-signal-attention/10 px-3 py-2.5 text-[12px] text-signal-attentionInk">
            <Shield className="mt-0.5 h-4 w-4 shrink-0" strokeWidth={1.5} />
            <div>
              <span className="font-medium">{decision.policy_override.policy_id}</span>
              <span className="text-ink-secondary"> — {decision.policy_override.reason}</span>
            </div>
          </div>
        )}

        <div className="space-y-2.5">
          <div className="flex items-baseline justify-between">
            <h3 className="text-[13px] font-medium text-ink-primary">{t('cost.equationTitle')}</h3>
            <span className="font-mono text-[11px] text-ink-muted">
              {t('cost.equationFormula')}
            </span>
          </div>

          {rows.length === 0 ? (
            <p className="rounded-lg border border-line-subtle bg-code px-3 py-3 text-[12px] text-ink-muted">
              {t('cost.noBreakdown')}
            </p>
          ) : (
            <div className="overflow-hidden rounded-lg border border-line-subtle bg-code">
              <div className="grid grid-cols-[110px_76px_64px_1fr] items-center gap-2 border-b border-line-subtle px-3 py-2 text-[12px] text-ink-muted">
                <span>{t('cost.colAction')}</span>
                <span className="text-right">{t('cost.colCompute')}</span>
                <span className="text-right">{t('cost.colBreachProb')}</span>
                <span className="text-right">{t('cost.colTotal')}</span>
              </div>

              {rows.map((row) => {
                const blocked = row.blocked_by_policy !== null;
                const barWidth = Math.max(4, Math.round((row.total_expected_cost_usd / maxCost) * 100));
                return (
                  <div
                    key={row.action}
                    className={`grid grid-cols-[110px_76px_64px_1fr] items-center gap-2 border-b border-line-subtle px-3 py-2.5 last:border-b-0 ${
                      row.selected ? 'bg-signal-positive/10' : ''
                    }`}
                  >
                    <div className="flex flex-col">
                      <span
                        className={`text-[13px] ${
                          blocked
                            ? 'text-ink-muted line-through'
                            : row.selected
                              ? 'font-medium text-ink-primary'
                              : 'text-ink-secondary'
                        }`}
                      >
                        {ACTION_LABEL[row.action] ?? row.action}
                      </span>
                      {blocked && (
                        <span className="text-[11px] text-signal-attentionInk">
                          {row.blocked_by_policy === 'sla_deadline_guard'
                            ? t('cost.slaGuard')
                            : row.blocked_by_policy}
                        </span>
                      )}
                    </div>

                    <span className="text-right font-mono text-[12px] tabular-nums text-ink-secondary">
                      {fmtMoney(row.compute_usd)}
                    </span>

                    <span className="text-right font-mono text-[12px] tabular-nums text-ink-secondary">
                      {row.breach_probability.toFixed(2)}
                    </span>

                    <div className="flex items-center justify-end gap-3">
                      <div className="hidden h-1 w-16 overflow-hidden rounded-full bg-elevated sm:block">
                        <div
                          className={`h-full rounded-full ${
                            row.selected ? 'bg-signal-positive' : 'bg-line-focus'
                          }`}
                          style={{ width: `${barWidth}%` }}
                        />
                      </div>
                      <span
                        className={`min-w-[74px] text-right font-mono text-[12px] font-medium tabular-nums ${
                          blocked
                            ? 'text-ink-muted line-through'
                            : row.selected
                              ? 'text-signal-positiveInk'
                              : 'text-ink-primary'
                        }`}
                      >
                        {fmtMoney(row.total_expected_cost_usd)}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        <div className="space-y-2">
          <div className="flex items-center justify-between text-[12px]">
            <span className="text-ink-muted">{t('cost.calibratedConfidence')}</span>
            <span className="font-mono tabular-nums text-ink-primary">
              {decision.confidence.toFixed(2)}{' '}
              <span className="text-ink-muted">
                {t('cost.threshold', { value: confidenceThreshold.toFixed(2) })}
              </span>
            </span>
          </div>
          <div className="relative h-1.5 w-full rounded-full bg-elevated">
            <div
              className={`h-full rounded-full ${
                aboveThreshold ? 'bg-signal-positive' : 'bg-signal-attention'
              }`}
              style={{ width: `${Math.min(100, Math.max(0, confPct))}%` }}
            />
            <span
              aria-hidden="true"
              title={t('cost.thresholdTitle', { value: confidenceThreshold.toFixed(2) })}
              className="absolute -top-0.5 h-2.5 w-px bg-ink-primary"
              style={{ left: `${thresholdPct}%` }}
            />
          </div>
          <p className="font-mono text-[11px] tabular-nums text-ink-muted">
            {t('cost.metaFooter', {
              provider: decision.decision_provider,
              latency: Math.round(decision.latency_ms),
              tokens: decision.output_tokens,
              sha: policyShortSha,
            })}
          </p>
        </div>

        {modelContext && (
          <div className="space-y-1.5 rounded-lg border border-line-subtle bg-code px-3 py-2.5">
            <div className="flex items-center justify-between gap-2 text-[12px]">
              <span className="inline-flex items-center gap-1.5 font-medium text-ink-primary">
                <Database className="h-3.5 w-3.5 text-signal-positiveInk" strokeWidth={1.5} />
                <span>{t('cost.blastTitle')}</span>
              </span>
              <span className="font-mono text-[11px] tabular-nums text-ink-muted">
                {modelContext.blast_radius.query_ms.toFixed(2)} ms Cypher
              </span>
            </div>
            <p className="font-mono text-[12px] tabular-nums text-ink-secondary">
              {t('cost.blastSummary', {
                count: modelContext.blast_radius.downstream_count,
                usd: modelContext.blast_radius.total_blast_radius_usd_per_hr.toLocaleString('en-US'),
              })}
              {modelContext.blast_radius.recent_rejections > 0
                ? t('cost.blastRejections', { count: modelContext.blast_radius.recent_rejections })
                : ''}
            </p>
          </div>
        )}

        <LineageBreadcrumb lineage={lineage} activeModel={event.dbt_model} />
      </div>
    </div>
  );
}
