import { Download } from 'lucide-react';
import type { AuditLogEntry, ShadowReport } from '../types/pipeguard';

interface ShadowAuditViewProps {
  shadowReport: ShadowReport | null;
  auditLogs: AuditLogEntry[];
}

export function ShadowAuditView({ shadowReport, auditLogs }: ShadowAuditViewProps) {
  return (
    <div className="min-h-0 flex-1 overflow-y-auto bg-canvas p-6">
      <div className="mx-auto max-w-4xl space-y-6">
        <div className="flex items-center justify-between gap-4">
          <div className="space-y-1">
            <h1 className="text-[15px] font-semibold tracking-[-0.015em] text-ink-primary">
              Gölge mod raporu ve denetim günlüğü
            </h1>
            <p className="text-[13px] text-ink-secondary">
              Salt-okunur 14 günlük etki özeti ve değiştirilemez yönetişim kayıtları.
            </p>
          </div>

          <a
            href="/api/v1/metrics/export?format=csv"
            className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-line-default bg-surface px-3 text-[13px] font-medium text-ink-primary transition-colors hover:border-line-focus"
          >
            <Download className="h-3.5 w-3.5 text-ink-secondary" strokeWidth={1.5} />
            <span>CSV dışa aktar</span>
          </a>
        </div>

        <section className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div className="rounded-xl border border-line-subtle bg-surface p-4">
            <p className="text-[12px] text-ink-muted">Öngörülen tasarruf</p>
            <p className="mt-1 font-mono text-[20px] font-medium tabular-nums text-signal-positiveInk">
              $
              {(shadowReport?.projected_savings_usd ?? 0).toLocaleString('en-US', {
                minimumFractionDigits: 2,
                maximumFractionDigits: 2,
              })}
            </p>
          </div>
          <div className="rounded-xl border border-line-subtle bg-surface p-4">
            <p className="text-[12px] text-ink-muted">Değerlendirilen karar</p>
            <p className="mt-1 font-mono text-[20px] font-medium tabular-nums text-ink-primary">
              {shadowReport?.total_decisions_evaluated ?? 0}
            </p>
          </div>
          <div className="rounded-xl border border-line-subtle bg-surface p-4">
            <p className="text-[12px] text-ink-muted">Test edilmiş PR</p>
            <p className="mt-1 font-mono text-[20px] font-medium tabular-nums text-ink-primary">
              {shadowReport?.verified_prs_count ?? 0}
            </p>
          </div>
          <div className="rounded-xl border border-line-subtle bg-surface p-4">
            <p className="text-[12px] text-ink-muted">İnsana devir oranı</p>
            <p className="mt-1 font-mono text-[20px] font-medium tabular-nums text-ink-primary">
              {(shadowReport?.human_escalation_rate_pct ?? 0).toFixed(1)}%
            </p>
          </div>
        </section>

        <section className="space-y-2">
          <h2 className="text-[13px] font-medium text-ink-primary">Denetim günlüğü</h2>
          <div className="overflow-hidden rounded-xl border border-line-subtle bg-surface">
            <div className="grid grid-cols-[150px_100px_180px_1fr] gap-3 border-b border-line-subtle px-4 py-2 text-[12px] text-ink-muted">
              <span>Zaman</span>
              <span>Aktör</span>
              <span>İşlem</span>
              <span>Son durum</span>
            </div>
            {auditLogs.length === 0 ? (
              <p className="px-4 py-6 text-[13px] text-ink-muted">Henüz denetim kaydı yok.</p>
            ) : (
              auditLogs.map((log) => (
                <div
                  key={log.id}
                  className="grid grid-cols-[150px_100px_180px_1fr] items-center gap-3 border-b border-line-subtle px-4 py-2.5 text-[12px] last:border-b-0"
                >
                  <span className="font-mono tabular-nums text-ink-muted">
                    {log.created_at.slice(0, 19).replace('T', ' ')}
                  </span>
                  <span className="text-ink-secondary">{log.actor}</span>
                  <span className="font-mono text-ink-primary">{log.action_type}</span>
                  <span className="truncate font-mono text-ink-secondary">
                    {JSON.stringify(log.after_state ?? {})}
                  </span>
                </div>
              ))
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
