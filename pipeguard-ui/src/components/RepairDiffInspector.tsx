import { AlertTriangle, Check, Database, Download, ExternalLink, Lock, X } from 'lucide-react';
import { useEffect, useState } from 'react';
import type { AutonomyMode, CodeRepairPatch, LineageGraph } from '../types/pipeguard';
import { LineageBreadcrumb } from './LineageBreadcrumb';

interface RepairDiffInspectorProps {
  patch: CodeRepairPatch | undefined;
  stage: 'GENERATING' | 'VERIFYING' | undefined;
  autonomyMode: AutonomyMode;
  lineage?: LineageGraph | null;
  activeModel?: string | null;
  onOpenPR: (patchId: string) => void;
  onReject: (patchId: string, reason?: string) => void;
}

export function RepairDiffInspector({
  patch,
  stage,
  autonomyMode,
  lineage = null,
  activeModel = null,
  onOpenPR,
  onReject,
}: RepairDiffInspectorProps) {
  const [rejecting, setRejecting] = useState(false);
  const [rejectReason, setRejectReason] = useState('');

  useEffect(() => {
    setRejecting(false);
    setRejectReason('');
  }, [patch?.patch_id]);

  if (!patch) {
    const step1Done = stage === 'VERIFYING';
    return (
      <div className="flex min-h-0 flex-1 flex-col justify-center bg-surface p-6">
        <div className="space-y-3">
          <p className="text-[14px] font-medium text-ink-primary">Onarım yaması hazırlanıyor</p>
          <ol className="space-y-2 font-mono text-[12px] text-ink-secondary">
            <li className={step1Done ? 'text-signal-positiveInk' : 'text-ink-primary'}>
              1. Yama üretiliyor (RepairProvider)
            </li>
            <li className={stage === 'VERIFYING' ? 'text-ink-primary' : 'text-ink-muted'}>
              2. İzole sandbox içinde dbt build doğrulanıyor
            </li>
            <li className="text-ink-muted">3. Satır ve kolon farkı kontrol ediliyor</li>
          </ol>
        </div>
      </div>
    );
  }

  const isLocal = patch.repair_provider.startsWith('local:');
  const verified = patch.sandbox_verification.passed && patch.safety_checks.eligible_for_pr;
  const escalated = patch.status === 'ESCALATED_TO_HUMAN' || !verified;
  const isShadow = autonomyMode === 'SHADOW';
  const diffLines = patch.unified_diff.split('\n');
  const graphMemory = patch.graph_memory_used;
  const hasGraphMemory = Boolean(
    graphMemory &&
      (graphMemory.operator_feedback.length > 0 || graphMemory.verified_repairs_count > 0),
  );

  return (
    <div className="flex min-h-0 flex-1 flex-col bg-surface">
      <div className="min-h-0 flex-1 space-y-4 overflow-y-auto p-5">
        <div className="flex items-start justify-between gap-3 border-b border-line-subtle pb-4">
          <div className="min-w-0 space-y-1">
            <h2 className="truncate font-mono text-[14px] font-medium text-ink-primary">
              {patch.file_path}
            </h2>
            <p className="text-[13px] text-ink-secondary">{patch.root_cause}</p>
          </div>

          <div
            className={`inline-flex shrink-0 items-center gap-1.5 font-mono text-[12px] ${
              isLocal ? 'text-signal-positiveInk' : 'text-ink-muted'
            }`}
          >
            {isLocal && <Lock className="h-3.5 w-3.5" strokeWidth={1.5} />}
            <span>{patch.repair_provider}</span>
          </div>
        </div>

        {verified ? (
          <div className="flex items-start gap-2.5 rounded-lg border border-signal-positive/30 bg-signal-positive/10 px-3 py-2.5">
            <Check className="mt-0.5 h-4 w-4 shrink-0 text-signal-positiveInk" strokeWidth={1.5} />
            <div className="space-y-0.5 font-mono text-[12px] tabular-nums">
              <p className="font-medium text-signal-positiveInk">
                {patch.sandbox_verification.command} geçti
              </p>
              <p className="text-ink-secondary">
                {patch.sandbox_verification.dbt_models_passed} model ·{' '}
                {patch.sandbox_verification.dbt_tests_passed} test ·{' '}
                {Math.round(patch.sandbox_verification.execution_ms)} ms · satır farkı{' '}
                {patch.sandbox_verification.row_count_before.toLocaleString('en-US')} →{' '}
                {patch.sandbox_verification.row_count_after.toLocaleString('en-US')} (
                {patch.sandbox_verification.row_diff_pct.toFixed(1)}%)
              </p>
            </div>
          </div>
        ) : (
          <div className="flex items-start gap-2.5 rounded-lg border border-signal-danger/35 bg-signal-danger/10 px-3 py-2.5">
            <X className="mt-0.5 h-4 w-4 shrink-0 text-signal-dangerInk" strokeWidth={1.5} />
            <div className="space-y-1 text-[12px]">
              <p className="font-medium text-signal-dangerInk">
                dbt build başarısız — PR açılmadı, insana devredildi
              </p>
              {patch.sandbox_verification.error_message && (
                <p className="font-mono text-ink-secondary">
                  {patch.sandbox_verification.error_message}
                </p>
              )}
            </div>
          </div>
        )}

        <div className="overflow-x-auto rounded-lg border border-line-subtle bg-code font-mono text-[12px] leading-[19px]">
          {diffLines.map((line, idx) => {
            const isAdd = line.startsWith('+') && !line.startsWith('+++');
            const isDel = line.startsWith('-') && !line.startsWith('---');
            const isHunk = line.startsWith('@@');
            return (
              <div
                key={idx}
                className={`flex px-3 whitespace-pre ${
                  isAdd
                    ? 'bg-signal-positive/10 text-signal-positiveInk'
                    : isDel
                      ? 'bg-signal-danger/10 text-signal-dangerInk'
                      : isHunk
                        ? 'bg-elevated text-ink-secondary'
                        : 'text-ink-secondary'
                }`}
              >
                <span className="w-8 shrink-0 select-none pr-3 text-right tabular-nums text-ink-muted">
                  {idx + 1}
                </span>
                <span>{line}</span>
              </div>
            );
          })}
        </div>

        {hasGraphMemory && graphMemory && (
          <section className="space-y-2 border-t border-line-subtle pt-4">
            <div className="flex items-baseline justify-between gap-3">
              <h3 className="inline-flex items-center gap-1.5 text-[12px] font-medium text-signal-positiveInk">
                <Database className="h-3.5 w-3.5" strokeWidth={1.5} />
                <span>Relate hafızasından bağlandı</span>
              </h3>
              <span className="font-mono text-[11px] tabular-nums text-ink-muted">
                {graphMemory.query_ms.toFixed(2)} ms Cypher
                {graphMemory.verified_repairs_count > 0
                  ? ` · ${graphMemory.verified_repairs_count} doğrulanmış yama`
                  : ''}
              </span>
            </div>
            {graphMemory.operator_feedback.length > 0 && (
              <div className="space-y-1.5">
                {graphMemory.operator_feedback.map((fb, idx) => (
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
          </section>
        )}

        <section className="space-y-2 border-t border-line-subtle pt-4">
          <div className="flex items-baseline justify-between gap-3">
            <h3 className="text-[12px] font-medium text-ink-muted">Değişiklik gerekçesi</h3>
            <span className="font-mono text-[11px] tabular-nums text-ink-muted">
              {patch.repair_provider} · {Math.round(patch.generation_latency_ms).toLocaleString('en-US')} ms
            </span>
          </div>
          <p className="rounded-lg border border-line-subtle bg-code px-3.5 py-3 text-[13px] leading-[1.55] text-ink-primary">
            {patch.summary}
          </p>
        </section>

        {patch.safety_checks.warnings.length > 0 && (
          <div className="flex items-start gap-2.5 rounded-lg border border-signal-attention/35 bg-signal-attention/10 px-3 py-2.5">
            <AlertTriangle
              className="mt-0.5 h-4 w-4 shrink-0 text-signal-attentionInk"
              strokeWidth={1.5}
            />
            <ul className="space-y-1 text-[12px] text-signal-attentionInk">
              {patch.safety_checks.warnings.map((warning, idx) => (
                <li key={idx}>{warning}</li>
              ))}
            </ul>
          </div>
        )}

        {patch.sandbox_verification.output_columns.length > 0 && (
          <section className="space-y-2">
            <h3 className="text-[12px] font-medium text-ink-muted">Çıktı kolonları</h3>
            <div className="flex flex-wrap gap-1.5">
              {patch.sandbox_verification.output_columns.map((col) => (
                <span
                  key={col}
                  className="rounded border border-line-subtle bg-code px-2 py-0.5 font-mono text-[12px] text-ink-secondary"
                >
                  {col}
                </span>
              ))}
            </div>
          </section>
        )}

        {lineage && lineage.nodes.length > 0 && (
          <LineageBreadcrumb lineage={lineage} activeModel={activeModel} />
        )}
      </div>

      {rejecting && !escalated && !isShadow && patch.status === 'PR_READY' && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const trimmed = rejectReason.trim();
            onReject(patch.patch_id, trimmed || undefined);
            setRejecting(false);
            setRejectReason('');
          }}
          className="flex shrink-0 items-center gap-2 border-t border-line-subtle bg-code px-5 py-2.5"
        >
          <input
            type="text"
            value={rejectReason}
            onChange={(e) => setRejectReason(e.target.value)}
            placeholder="Neden reddediyorsunuz? (Relate hafızasına kaydedilir)"
            className="h-8 min-w-0 flex-1 rounded-lg border border-line-default bg-surface px-3 text-[12px] text-ink-primary placeholder:text-ink-muted focus:border-line-focus focus:outline-none"
          />
          <button
            type="button"
            onClick={() => {
              setRejecting(false);
              setRejectReason('');
            }}
            className="h-8 shrink-0 rounded-lg border border-line-default px-2.5 text-[12px] text-ink-secondary transition-colors hover:border-line-focus hover:text-ink-primary"
          >
            İptal
          </button>
          <button
            type="submit"
            className="h-8 shrink-0 rounded-lg border border-signal-danger/40 bg-signal-danger/15 px-3 text-[12px] font-medium text-signal-dangerInk transition-colors hover:bg-signal-danger/25"
          >
            Kaydet ve reddet
          </button>
        </form>
      )}

      <div className="flex h-[52px] shrink-0 items-center justify-between gap-3 border-t border-line-subtle bg-surface px-5">
        <span className="truncate text-[12px] text-ink-muted">
          Production&apos;a otomatik birleştirme kapalı
          {patch.pr_branch ? ` · ${patch.pr_branch}` : ''}
        </span>

        <div className="flex shrink-0 items-center gap-2">
          {patch.status === 'PR_OPENED' ? (
            patch.pr_url ? (
              <a
                href={patch.pr_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-line-default bg-elevated px-3 text-[13px] font-medium text-ink-primary transition-colors hover:border-line-focus"
              >
                <span>GitHub PR aç</span>
                <ExternalLink className="h-3.5 w-3.5 text-ink-secondary" strokeWidth={1.5} />
              </a>
            ) : (
              <a
                href={`/api/v1/patches/${patch.patch_id}/download`}
                className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-line-default bg-elevated px-3 text-[13px] font-medium text-ink-primary transition-colors hover:border-line-focus"
              >
                <Download className="h-3.5 w-3.5 text-ink-secondary" strokeWidth={1.5} />
                <span>.patch indir</span>
              </a>
            )
          ) : patch.status === 'REJECTED' ? (
            <span className="text-[12px] text-ink-muted">Reddedildi · Relate hafızasına işlendi</span>
          ) : !escalated && !isShadow && patch.status === 'PR_READY' ? (
            <>
              <button
                type="button"
                onClick={() => setRejecting(true)}
                className="h-8 rounded-lg border border-line-default px-3 text-[13px] text-ink-secondary transition-colors hover:border-line-focus hover:text-ink-primary"
              >
                Reddet
              </button>
              <button
                type="button"
                onClick={() => onOpenPR(patch.patch_id)}
                className="h-8 rounded-lg bg-signal-positive px-3.5 text-[13px] font-medium text-canvas transition-colors hover:bg-signal-positiveInk"
              >
                Test edilmiş PR aç
              </button>
            </>
          ) : isShadow && !escalated ? (
            <span className="text-[12px] text-ink-muted">Gölge modda PR kapalı</span>
          ) : null}
        </div>
      </div>
    </div>
  );
}
