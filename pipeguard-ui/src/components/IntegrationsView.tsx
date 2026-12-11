import { Check, Copy, Lock } from 'lucide-react';
import { useState } from 'react';
import { type MessageKey, useI18n } from '../i18n';
import type {
  CalibrationSimulation,
  IntegrationItem,
  ProviderConfig,
} from '../types/pipeguard';

interface IntegrationsViewProps {
  providers: ProviderConfig;
  integrations: IntegrationItem[];
  confidenceThreshold: number;
  onSwitchProvider: (providerId: string) => void;
  onSimulateCalibration: (threshold: number) => Promise<CalibrationSimulation>;
  onSaveThreshold: (threshold: number) => void;
}

const SETUP_STEPS: Array<{
  id: string;
  titleKey: MessageKey;
  descKey: MessageKey;
  code: string;
}> = [
  {
    id: 'install',
    titleKey: 'integrations.step1Title',
    descKey: 'integrations.step1Desc',
    code: 'uv pip install -e ./integrations\n# or: pip install -e ./integrations',
  },
  {
    id: 'env',
    titleKey: 'integrations.step2Title',
    descKey: 'integrations.step2Desc',
    code: 'export PIPEGUARD_API_URL=http://localhost:8000\nexport PIPEGUARD_INGEST_KEY=<your_pipeguard_ingest_key>',
  },
  {
    id: 'dag',
    titleKey: 'integrations.step3Title',
    descKey: 'integrations.step3Desc',
    code: [
      'from pipeguard_airflow import make_on_failure_callback, make_pre_execute_hook',
      '',
      'default_args = {',
      '    "pre_execute": make_pre_execute_hook(),          # < 450 ms fail-open, metadata only',
      '    "on_failure_callback": make_on_failure_callback(), # Relate memory + dbt build sandbox',
      '}',
    ].join('\n'),
  },
  {
    id: 'dbt',
    titleKey: 'integrations.step4Title',
    descKey: 'integrations.step4Desc',
    code: [
      'models:',
      '  - name: fct_regional_revenue',
      '    meta:',
      '      pipeguard:',
      '        tier: critical',
      '        sla: "06:00"',
      '        breach_cost_per_hour: 7000',
      '        domain: finance',
    ].join('\n'),
  },
];

export function IntegrationsView({
  providers,
  integrations,
  confidenceThreshold,
  onSwitchProvider,
  onSimulateCalibration,
  onSaveThreshold,
}: IntegrationsViewProps) {
  const { t } = useI18n();
  const [draftThreshold, setDraftThreshold] = useState(confidenceThreshold);
  const [simulation, setSimulation] = useState<CalibrationSimulation | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const handleThresholdChange = async (value: number) => {
    setDraftThreshold(value);
    try {
      const res = await onSimulateCalibration(value);
      setSimulation(res);
    } catch {
      // Ignore transient preview error
    }
  };

  const handleCopy = (id: string, text: string) => {
    void navigator.clipboard?.writeText(text).catch(() => {});
    setCopiedId(id);
    window.setTimeout(() => {
      setCopiedId((curr) => (curr === id ? null : curr));
    }, 1600);
  };

  return (
    <div className="min-h-0 flex-1 overflow-y-auto bg-canvas p-6">
      <div className="mx-auto max-w-3xl space-y-6">
        <div className="space-y-1">
          <h1 className="text-[15px] font-semibold tracking-[-0.015em] text-ink-primary">
            {t('integrations.title')}
          </h1>
          <p className="text-[13px] text-ink-secondary">{t('integrations.subtitle')}</p>
        </div>

        <section className="space-y-3 rounded-xl border border-line-subtle bg-surface p-5">
          <div className="flex items-baseline justify-between">
            <h2 className="text-[13px] font-medium text-ink-primary">
              {t('integrations.repairModelTitle')}
            </h2>
            <span className="font-mono text-[12px] text-ink-muted">
              {t('integrations.decisionLabel', { provider: providers.decision_provider })}
            </span>
          </div>

          <div
            role="radiogroup"
            aria-label={t('integrations.providerGroupAria')}
            className="grid gap-3 sm:grid-cols-2"
          >
            {(providers.available_repair_providers ?? []).map((opt) => (
              <button
                key={opt.id}
                type="button"
                role="radio"
                aria-checked={opt.active}
                onClick={() => onSwitchProvider(opt.id)}
                className={`flex flex-col items-start gap-1.5 rounded-lg border p-4 text-left transition-colors ${
                  opt.active
                    ? 'border-line-focus bg-elevated'
                    : 'border-line-subtle bg-code hover:border-line-default'
                }`}
              >
                <div className="flex w-full items-center justify-between gap-2">
                  <span className="font-mono text-[13px] font-medium text-ink-primary">
                    {opt.id}
                  </span>
                  {opt.local_only_code && (
                    <Lock className="h-3.5 w-3.5 text-signal-positiveInk" strokeWidth={1.5} />
                  )}
                </div>
                <span className="text-[12px] text-ink-secondary">
                  {opt.local_only_code ? t('integrations.localDesc') : t('integrations.cloudDesc')}
                </span>
              </button>
            ))}
          </div>
        </section>

        <section className="space-y-3 rounded-xl border border-line-subtle bg-surface p-5">
          <div className="flex items-center justify-between">
            <label htmlFor="threshold-slider" className="text-[13px] font-medium text-ink-primary">
              {t('integrations.calibrationTitle')}
            </label>
            <span className="font-mono text-[13px] font-medium tabular-nums text-ink-primary">
              {draftThreshold.toFixed(2)}
            </span>
          </div>

          <input
            id="threshold-slider"
            aria-label={t('integrations.thresholdAria')}
            type="range"
            min={0.7}
            max={0.99}
            step={0.01}
            value={draftThreshold}
            onChange={(e) => void handleThresholdChange(Number(e.target.value))}
            className="w-full accent-signal-positive"
          />

          <div className="flex items-center justify-between gap-4">
            <div className="font-mono text-[12px] tabular-nums text-ink-secondary">
              {simulation ? (
                <>
                  {t('integrations.calibrationSummary', {
                    decisions: simulation.evaluated_decisions,
                  })}
                  <span className="text-signal-positiveInk">
                    {simulation.delta_auto_saved_usd >= 0 ? '+' : ''}$
                    {simulation.delta_auto_saved_usd.toFixed(2)}
                  </span>
                  {t('integrations.calibrationDelta', {
                    reviews: simulation.delta_manual_reviews,
                  })}
                </>
              ) : (
                t('integrations.calibrationHint')
              )}
            </div>

            <button
              type="button"
              onClick={() => onSaveThreshold(draftThreshold)}
              className="h-8 shrink-0 rounded-lg border border-line-default bg-elevated px-3 text-[13px] font-medium text-ink-primary transition-[colors,transform] duration-150 hover:border-line-focus active:scale-[0.98]"
            >
              {t('integrations.saveThreshold')}
            </button>
          </div>
        </section>

        <section className="space-y-3 rounded-xl border border-line-subtle bg-surface p-5">
          <h2 className="text-[13px] font-medium text-ink-primary">
            {t('integrations.orchestratorsTitle')}
          </h2>

          <div className="divide-y divide-line-subtle rounded-lg border border-line-subtle bg-code">
            {integrations.map((item) => (
              <div key={item.provider} className="flex items-center justify-between px-3.5 py-2.5">
                <div className="space-y-0.5">
                  <p className="text-[13px] text-ink-primary">{item.name}</p>
                  <p className="font-mono text-[11px] text-ink-muted">{item.provider}</p>
                </div>
                <span className="font-mono text-[12px] text-ink-secondary">{item.status}</span>
              </div>
            ))}
          </div>
        </section>

        <section className="space-y-4 rounded-xl border border-line-subtle bg-surface p-5">
          <div className="space-y-1 border-b border-line-subtle pb-3">
            <h2 className="text-[13px] font-medium text-ink-primary">
              {t('integrations.setupGuideTitle')}
            </h2>
            <p className="text-[12px] text-ink-secondary">{t('integrations.setupGuideSubtitle')}</p>
          </div>

          <div className="space-y-4">
            {SETUP_STEPS.map((step) => {
              const isCopied = copiedId === step.id;
              return (
                <div key={step.id} className="space-y-2">
                  <div className="flex items-baseline justify-between gap-3">
                    <div className="space-y-0.5">
                      <h3 className="text-[13px] font-medium text-ink-primary">
                        {t(step.titleKey)}
                      </h3>
                      <p className="text-[12px] text-ink-secondary">{t(step.descKey)}</p>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleCopy(step.id, step.code)}
                      className="inline-flex h-7 shrink-0 items-center gap-1.5 rounded-md border border-line-default bg-code px-2.5 text-[11px] text-ink-secondary transition-colors hover:border-line-focus hover:text-ink-primary"
                    >
                      {isCopied ? (
                        <Check className="h-3.5 w-3.5 text-signal-positiveInk" strokeWidth={1.5} />
                      ) : (
                        <Copy className="h-3.5 w-3.5" strokeWidth={1.5} />
                      )}
                      <span>{isCopied ? t('integrations.copied') : t('integrations.copy')}</span>
                    </button>
                  </div>
                  <pre className="overflow-x-auto rounded-lg border border-line-subtle bg-code p-3 font-mono text-[12px] leading-[19px] text-ink-primary">
                    {step.code}
                  </pre>
                </div>
              );
            })}
          </div>

          <div className="rounded-lg border border-signal-positive/30 bg-signal-positive/10 px-3.5 py-3">
            <p className="text-[12px] font-medium text-signal-positiveInk">
              {t('integrations.localTryTitle')}
            </p>
            <p className="mt-0.5 text-[12px] text-ink-secondary">
              {t('integrations.localTryDesc')}
            </p>
          </div>
        </section>
      </div>
    </div>
  );
}
