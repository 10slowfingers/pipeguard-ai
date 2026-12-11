import { X } from 'lucide-react';
import { useState } from 'react';
import { useI18n } from '../i18n';
import type { PolicyPreviewResponse, PolicyProposal } from '../types/pipeguard';

interface PolicyDrawerProps {
  open: boolean;
  policies: PolicyProposal[];
  onClose: () => void;
  onPreview: (rule: string) => Promise<PolicyPreviewResponse>;
  onCreate: (rule: string) => Promise<PolicyProposal>;
  onMerge: (policyId: string) => void;
}

export function PolicyDrawer({
  open,
  policies,
  onClose,
  onPreview,
  onCreate,
  onMerge,
}: PolicyDrawerProps) {
  const { t } = useI18n();
  const [ruleText, setRuleText] = useState('');
  const [preview, setPreview] = useState<PolicyPreviewResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!open) return null;

  const exampleRule = t('policy.exampleRule');

  const handlePreview = async () => {
    if (!ruleText.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const res = await onPreview(ruleText.trim());
      setPreview(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : t('policy.compileError'));
    } finally {
      setLoading(false);
    }
  };

  const handleCreate = async () => {
    if (!ruleText.trim()) return;
    setLoading(true);
    setError(null);
    try {
      await onCreate(ruleText.trim());
      setRuleText('');
      setPreview(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : t('policy.createError'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-label={t('policy.title')}
      className="pg-animate-backdrop fixed inset-0 z-40 flex justify-end bg-canvas/70"
    >
      <div className="pg-animate-drawer flex h-full w-full max-w-[520px] flex-col border-l border-line-default bg-elevated">
        <div className="flex h-[52px] shrink-0 items-center justify-between border-b border-line-subtle px-6">
          <h2 className="text-[15px] font-semibold tracking-[-0.015em] text-ink-primary">
            {t('policy.title')}
          </h2>
          <button
            type="button"
            aria-label={t('policy.close')}
            onClick={onClose}
            className="flex h-8 w-8 items-center justify-center rounded-lg text-ink-muted transition-colors hover:bg-surface hover:text-ink-primary"
          >
            <X className="h-4 w-4" strokeWidth={1.5} />
          </button>
        </div>

        <div className="min-h-0 flex-1 space-y-5 overflow-y-auto p-6">
          <div className="space-y-2">
            <label htmlFor="nl-policy-input" className="block text-[13px] text-ink-secondary">
              {t('policy.nlLabel')}
            </label>
            <textarea
              id="nl-policy-input"
              aria-label={t('policy.nlLabel')}
              rows={3}
              value={ruleText}
              onChange={(e) => {
                setRuleText(e.target.value);
                setPreview(null);
              }}
              placeholder={exampleRule}
              className="w-full rounded-lg border border-line-default bg-surface px-3 py-2.5 text-[13px] text-ink-primary placeholder:text-ink-muted focus:border-line-focus focus:outline-none"
            />
            <button
              type="button"
              onClick={() => setRuleText(exampleRule)}
              className="text-[12px] text-ink-muted transition-colors hover:text-ink-secondary"
            >
              {t('policy.examplePrefix', { rule: exampleRule })}
            </button>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={loading || !ruleText.trim()}
              onClick={handlePreview}
              className="h-8 rounded-lg border border-line-default bg-surface px-3 text-[13px] font-medium text-ink-primary transition-[colors,transform] duration-150 hover:border-line-focus active:scale-[0.98] disabled:opacity-50"
            >
              {t('policy.previewBtn')}
            </button>

            {preview && (
              <button
                type="button"
                disabled={loading}
                onClick={handleCreate}
                className="h-8 rounded-lg bg-signal-positive px-3.5 text-[13px] font-medium text-canvas transition-[colors,transform] duration-150 hover:bg-signal-positiveInk active:scale-[0.98] disabled:opacity-50"
              >
                {t('policy.createPrBtn')}
              </button>
            )}
          </div>

          {error && <p className="text-[12px] text-signal-dangerInk">{error}</p>}

          {preview && (
            <div className="pg-animate-bar space-y-3">
              <div className="rounded-lg border border-signal-positive/30 bg-signal-positive/10 px-3 py-2.5 text-[12px] text-ink-primary">
                {t('policy.impactPrefix', { evaluated: preview.impact_preview.evaluated_events })}
                <span className="font-medium">
                  {t('policy.impactAffected', { affected: preview.impact_preview.affected_events })}
                </span>
                {' · '}
                <span className="font-mono font-medium tabular-nums text-signal-positiveInk">
                  +${preview.impact_preview.projected_extra_savings_usd.toFixed(2)}
                </span>
                {t('policy.impactExtraSavings')}
              </div>

              <pre className="overflow-x-auto rounded-lg border border-line-subtle bg-code p-3 font-mono text-[12px] leading-[19px] text-ink-secondary">
                {preview.yaml_diff}
              </pre>
            </div>
          )}

          <div className="space-y-2 border-t border-line-subtle pt-5">
            <h3 className="text-[13px] font-medium text-ink-primary">{t('policy.queueTitle')}</h3>
            {policies.length === 0 ? (
              <p className="text-[12px] text-ink-muted">{t('policy.emptyQueue')}</p>
            ) : (
              <div className="divide-y divide-line-subtle rounded-lg border border-line-subtle bg-surface">
                {policies.map((pol) => (
                  <div
                    key={pol.policy_id}
                    className="flex items-center justify-between gap-3 px-3 py-2.5"
                  >
                    <div className="min-w-0 space-y-0.5">
                      <p className="truncate text-[13px] text-ink-primary">
                        {pol.natural_language_rule}
                      </p>
                      <p className="font-mono text-[11px] text-ink-muted">
                        {pol.git_status === 'MERGED'
                          ? t('policy.statusMerged')
                          : t('policy.statusPending')}
                      </p>
                    </div>
                    {pol.git_status === 'PENDING_MERGE' && (
                      <button
                        type="button"
                        onClick={() => onMerge(pol.policy_id)}
                        className="h-7 shrink-0 rounded-md border border-line-default bg-elevated px-2.5 text-[12px] font-medium text-ink-primary transition-colors hover:border-line-focus"
                      >
                        {t('policy.mergeBtn')}
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
