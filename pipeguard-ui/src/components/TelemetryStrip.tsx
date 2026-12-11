import { useI18n } from '../i18n';
import type { AutonomyMode, MetricsSummary } from '../types/pipeguard';

interface TelemetryStripProps {
  metrics: MetricsSummary;
  autonomyMode: AutonomyMode;
}

function formatUsd(value: number): string {
  return `$${value.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

export function TelemetryStrip({ metrics, autonomyMode }: TelemetryStripProps) {
  const { t } = useI18n();
  const isShadow = autonomyMode === 'SHADOW';
  const savings = isShadow ? metrics.simulated_saved_usd : metrics.saved_compute_usd;

  return (
    <section
      aria-label={t('telemetry.aria')}
      className="flex h-[44px] shrink-0 items-center gap-6 overflow-x-auto border-b border-line-subtle bg-surface px-5"
    >
      <div className="flex items-baseline gap-2 whitespace-nowrap">
        <span className="text-[12px] text-ink-muted">
          {isShadow ? t('telemetry.simulatedSavings') : t('telemetry.savings')}
        </span>
        <span
          className={`font-mono text-[13px] font-medium tabular-nums ${
            isShadow ? 'text-ink-secondary' : 'text-signal-positiveInk'
          }`}
        >
          {formatUsd(savings)}
        </span>
        <span className="font-mono text-[12px] tabular-nums text-ink-muted">
          AI ${metrics.total_ai_cost_usd.toFixed(4)}
        </span>
      </div>

      <span className="h-4 w-px shrink-0 bg-line-subtle" aria-hidden="true" />

      <div className="flex items-baseline gap-2 whitespace-nowrap">
        <span className="text-[12px] text-ink-muted">{t('telemetry.breachesPrevented')}</span>
        <span className="font-mono text-[13px] font-medium tabular-nums text-ink-primary">
          {metrics.sla_breaches_prevented}
        </span>
      </div>

      <span className="h-4 w-px shrink-0 bg-line-subtle" aria-hidden="true" />

      <div className="flex items-baseline gap-2 whitespace-nowrap">
        <span className="text-[12px] text-ink-muted">{t('telemetry.verifiedPrs')}</span>
        <span className="font-mono text-[13px] font-medium tabular-nums text-ink-primary">
          {metrics.verified_prs_opened}
        </span>
        {metrics.escalated_to_human_count > 0 && (
          <span className="font-mono text-[12px] tabular-nums text-ink-muted">
            {t('telemetry.escalatedCount', { count: metrics.escalated_to_human_count })}
          </span>
        )}
      </div>

      <span className="h-4 w-px shrink-0 bg-line-subtle" aria-hidden="true" />

      <div className="flex items-baseline gap-2 whitespace-nowrap">
        <span className="text-[12px] text-ink-muted">{t('telemetry.decisionLatency')}</span>
        <span className="font-mono text-[13px] font-medium tabular-nums text-ink-primary">
          {Math.round(metrics.avg_decision_latency_ms)} ms
        </span>
        <span className="font-mono text-[12px] tabular-nums text-ink-muted">
          {t('telemetry.zeroOutputTok')}
        </span>
      </div>
    </section>
  );
}
