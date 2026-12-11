import {
  ArrowDownRight,
  ArrowUp,
  ArrowUpRight,
  Clock,
  GitPullRequest,
  Hand,
  Play,
  Search,
} from 'lucide-react';
import { useMemo, useState } from 'react';
import { useI18n } from '../i18n';
import type { ActionType, CodeRepairPatch, EventDecisionRecord } from '../types/pipeguard';

type FilterKind = 'all' | 'pending' | 'repair' | 'savings';

interface DecisionLedgerProps {
  records: EventDecisionRecord[];
  patchesByDecisionId: Record<string, CodeRepairPatch>;
  selectedDecisionId: string | null;
  bufferedCount: number;
  onSelect: (decisionId: string) => void;
  onFlushBuffer: () => void;
  onScrollLockChange: (locked: boolean) => void;
  onGoToIntegrations: () => void;
}

const ACTION_META: Record<ActionType, { label: string; Icon: typeof Play; textClass: string }> = {
  SCALE_UP: { label: 'Scale up', Icon: ArrowUpRight, textClass: 'text-ink-primary' },
  DEFER: { label: 'Defer', Icon: Clock, textClass: 'text-ink-secondary' },
  DOWNGRADE: { label: 'Downgrade', Icon: ArrowDownRight, textClass: 'text-ink-secondary' },
  RUN_NOW: { label: 'Run now', Icon: Play, textClass: 'text-ink-muted' },
  REPAIR_CODE: { label: 'Repair PR', Icon: GitPullRequest, textClass: 'text-signal-dangerInk' },
  ASK_HUMAN: { label: 'Ask human', Icon: Hand, textClass: 'text-signal-attentionInk' },
};

function formatImpact(delta: number): { text: string; className: string } {
  if (delta > 0) return { text: `+$${delta.toFixed(2)}`, className: 'text-signal-positiveInk' };
  if (delta < 0) return { text: `-$${Math.abs(delta).toFixed(2)}`, className: 'text-ink-secondary' };
  return { text: '$0.00', className: 'text-ink-muted' };
}

export function DecisionLedger({
  records,
  patchesByDecisionId,
  selectedDecisionId,
  bufferedCount,
  onSelect,
  onFlushBuffer,
  onScrollLockChange,
  onGoToIntegrations,
}: DecisionLedgerProps) {
  const { t } = useI18n();
  const [filter, setFilter] = useState<FilterKind>('all');
  const [query, setQuery] = useState('');

  const pendingCount = useMemo(
    () =>
      records.filter(
        (r) => r.decision.execution_status === 'PENDING_APPROVAL' || r.decision.action === 'ASK_HUMAN',
      ).length,
    [records],
  );

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    return records.filter((r) => {
      if (
        filter === 'pending' &&
        r.decision.execution_status !== 'PENDING_APPROVAL' &&
        r.decision.action !== 'ASK_HUMAN'
      ) {
        return false;
      }
      if (filter === 'repair' && r.decision.action !== 'REPAIR_CODE') return false;
      if (filter === 'savings' && !['DEFER', 'DOWNGRADE'].includes(r.decision.action)) return false;
      if (q) {
        const hay = `${r.event.dbt_model ?? ''} ${r.event.dag_id} ${r.event.task_id}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [records, filter, query]);

  const filterTabs: Array<{ id: FilterKind; label: string }> = [
    { id: 'all', label: t('ledger.filterAll') },
    {
      id: 'pending',
      label:
        pendingCount > 0
          ? t('ledger.filterPendingCount', { count: pendingCount })
          : t('ledger.filterPending'),
    },
    { id: 'repair', label: t('ledger.filterRepair') },
    { id: 'savings', label: t('ledger.filterSavings') },
  ];

  return (
    <div className="flex min-h-0 flex-1 flex-col border-r border-line-subtle bg-surface">
      <div className="flex h-10 shrink-0 items-center justify-between gap-2 border-b border-line-subtle px-5">
        <div className="flex items-center gap-1">
          {filterTabs.map((tab) => {
            const active = filter === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setFilter(tab.id)}
                className={`h-7 rounded-md px-2.5 text-[12px] transition-colors ${
                  active
                    ? 'bg-elevated font-medium text-ink-primary'
                    : 'text-ink-muted hover:text-ink-secondary'
                }`}
              >
                {tab.label}
              </button>
            );
          })}
        </div>

        <label className="flex h-7 items-center gap-1.5 rounded-md border border-line-subtle bg-canvas px-2 text-ink-muted focus-within:border-line-default">
          <Search className="h-3.5 w-3.5" strokeWidth={1.5} />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={t('ledger.searchPlaceholder')}
            aria-label={t('ledger.searchAria')}
            className="w-28 bg-transparent text-[12px] text-ink-primary placeholder:text-ink-muted focus:outline-none"
          />
        </label>
      </div>

      {bufferedCount > 0 && (
        <button
          type="button"
          onClick={onFlushBuffer}
          className="pg-animate-bar flex h-8 shrink-0 items-center justify-center gap-1.5 border-b border-line-subtle bg-elevated text-[12px] font-medium text-ink-primary transition-colors hover:bg-elevated/80"
        >
          <ArrowUp className="h-3.5 w-3.5 text-ink-secondary" strokeWidth={1.5} />
          <span>{t('ledger.newDecisions', { count: bufferedCount })}</span>
        </button>
      )}

      {records.length === 0 ? (
        <div className="flex flex-1 items-center justify-center p-6">
          <div className="w-full max-w-sm space-y-4 text-left">
            <div className="space-y-1">
              <p className="text-[14px] font-medium text-ink-primary">{t('ledger.emptyTitle')}</p>
              <p className="text-[13px] text-ink-secondary">{t('ledger.emptyBody')}</p>
            </div>
            <div className="rounded-lg border border-line-subtle bg-code px-3 py-2.5 font-mono text-[12px] text-ink-primary">
              pip install pipeguard-airflow
            </div>
            <button
              type="button"
              onClick={onGoToIntegrations}
              className="text-[13px] font-medium text-ink-secondary transition-colors hover:text-ink-primary"
            >
              {t('ledger.setupGuide')}
            </button>
          </div>
        </div>
      ) : (
        <div
          className="min-h-0 flex-1 overflow-y-auto"
          onScroll={(e) => onScrollLockChange(e.currentTarget.scrollTop > 48)}
        >
          <div className="grid h-8 grid-cols-[minmax(0,1fr)_120px_84px_92px] items-center gap-3 border-b border-line-subtle px-5 text-[12px] text-ink-muted">
            <span>{t('ledger.colModel')}</span>
            <span>{t('ledger.colAction')}</span>
            <span className="text-right">{t('ledger.colImpact')}</span>
            <span className="text-right">{t('ledger.colStatus')}</span>
          </div>

          {visible.map(({ event, decision }) => {
            const selected = decision.decision_id === selectedDecisionId;
            const patch = patchesByDecisionId[decision.decision_id];
            const actionMeta = ACTION_META[decision.action];
            const ActionIcon = actionMeta.Icon;
            const impact = formatImpact(decision.estimated_cost_delta_usd);
            const label = event.dbt_model ?? event.task_id;

            let statusNode = (
              <span className="font-mono text-[12px] tabular-nums text-ink-muted">
                {Math.round(decision.latency_ms)} ms
              </span>
            );

            if (patch?.status === 'ESCALATED_TO_HUMAN') {
              statusNode = (
                <span className="inline-flex items-center justify-end gap-1.5 text-[12px] text-signal-dangerInk">
                  <span className="h-1.5 w-1.5 rounded-full bg-signal-danger" />
                  {t('ledger.statusFailed')}
                </span>
              );
            } else if (patch?.status === 'PR_READY') {
              statusNode = (
                <span className="inline-flex items-center justify-end gap-1.5 text-[12px] text-signal-positiveInk">
                  <span className="h-1.5 w-1.5 rounded-full bg-signal-positive" />
                  {t('ledger.statusPrReady')}
                </span>
              );
            } else if (patch?.status === 'PR_OPENED') {
              statusNode = (
                <span className="inline-flex items-center justify-end gap-1.5 text-[12px] text-ink-secondary">
                  <span className="h-1.5 w-1.5 rounded-full bg-signal-positive" />
                  {t('ledger.statusPrOpened')}
                </span>
              );
            } else if (decision.execution_status === 'PENDING_APPROVAL') {
              statusNode = (
                <span className="inline-flex items-center justify-end gap-1.5 text-[12px] text-signal-attentionInk">
                  <span className="h-1.5 w-1.5 rounded-full bg-signal-attention" />
                  {t('ledger.statusPending')}
                </span>
              );
            } else if (decision.execution_status === 'SIMULATED') {
              statusNode = <span className="text-[12px] text-ink-muted">{t('ledger.statusSimulated')}</span>;
            }

            return (
              <button
                key={decision.decision_id}
                type="button"
                onClick={() => onSelect(decision.decision_id)}
                className={`grid h-[44px] w-full grid-cols-[minmax(0,1fr)_120px_84px_92px] items-center gap-3 border-b border-line-subtle px-5 text-left transition-colors focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-inset focus-visible:ring-line-focus ${
                  selected
                    ? 'border-l-2 border-l-ink-primary bg-elevated pl-[18px]'
                    : 'hover:bg-elevated/60'
                }`}
              >
                <div className="flex min-w-0 items-center gap-2">
                  <span className="truncate font-mono text-[13px] font-medium text-ink-primary">
                    {label}
                  </span>
                  {event.sla.inherited_from && (
                    <span className="shrink-0 font-mono text-[12px] text-ink-secondary">
                      ↳ {event.sla.business_criticality}
                    </span>
                  )}
                  {event.source_mode === 'demo' && (
                    <span className="shrink-0 font-mono text-[11px] text-ink-muted">demo</span>
                  )}
                </div>

                <div className={`flex items-center gap-2 text-[13px] ${actionMeta.textClass}`}>
                  <ActionIcon className="h-4 w-4 shrink-0" strokeWidth={1.5} />
                  <span className="truncate">{actionMeta.label}</span>
                </div>

                <span
                  className={`text-right font-mono text-[12px] tabular-nums ${impact.className}`}
                >
                  {impact.text}
                </span>

                <div className="flex justify-end">{statusNode}</div>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
