import { Lock } from 'lucide-react';
import { useState } from 'react';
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

export function IntegrationsView({
  providers,
  integrations,
  confidenceThreshold,
  onSwitchProvider,
  onSimulateCalibration,
  onSaveThreshold,
}: IntegrationsViewProps) {
  const [draftThreshold, setDraftThreshold] = useState(confidenceThreshold);
  const [simulation, setSimulation] = useState<CalibrationSimulation | null>(null);

  const handleThresholdChange = async (value: number) => {
    setDraftThreshold(value);
    try {
      const res = await onSimulateCalibration(value);
      setSimulation(res);
    } catch {
      // Ignore transient preview error
    }
  };

  return (
    <div className="min-h-0 flex-1 overflow-y-auto bg-canvas p-6">
      <div className="mx-auto max-w-3xl space-y-6">
        <div className="space-y-1">
          <h1 className="text-[15px] font-semibold tracking-[-0.015em] text-ink-primary">
            Bağlantılar ve modeller
          </h1>
          <p className="text-[13px] text-ink-secondary">
            Karar katmanına yalnızca olay metadata&apos;sı gider; kaynak kod gönderilmez.
          </p>
        </div>

        <section className="space-y-3 rounded-xl border border-line-subtle bg-surface p-5">
          <div className="flex items-baseline justify-between">
            <h2 className="text-[13px] font-medium text-ink-primary">Onarım modeli (RepairProvider)</h2>
            <span className="font-mono text-[12px] text-ink-muted">
              Karar: {providers.decision_provider}
            </span>
          </div>

          <div role="radiogroup" aria-label="Onarım sağlayıcısı" className="grid gap-3 sm:grid-cols-2">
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
                  {opt.local_only_code
                    ? 'Apache 2.0 — kaynak kod makinenizden çıkmaz'
                    : 'OpenRouter bulut — 1M token bağlam penceresi'}
                </span>
              </button>
            ))}
          </div>
        </section>

        <section className="space-y-3 rounded-xl border border-line-subtle bg-surface p-5">
          <div className="flex items-center justify-between">
            <label htmlFor="threshold-slider" className="text-[13px] font-medium text-ink-primary">
              Güven eşiği kalibrasyonu
            </label>
            <span className="font-mono text-[13px] font-medium tabular-nums text-ink-primary">
              {draftThreshold.toFixed(2)}
            </span>
          </div>

          <input
            id="threshold-slider"
            aria-label="Güven eşiği"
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
                  {simulation.evaluated_decisions} karar ·{' '}
                  <span className="text-signal-positiveInk">
                    {simulation.delta_auto_saved_usd >= 0 ? '+' : ''}$
                    {simulation.delta_auto_saved_usd.toFixed(2)}
                  </span>{' '}
                  otonom fark · {simulation.delta_manual_reviews} manuel onay farkı
                </>
              ) : (
                'Geçmiş kararlar üzerinde eşik etkisini görmek için kaydırın.'
              )}
            </div>

            <button
              type="button"
              onClick={() => onSaveThreshold(draftThreshold)}
              className="h-8 shrink-0 rounded-lg border border-line-default bg-elevated px-3 text-[13px] font-medium text-ink-primary transition-colors hover:border-line-focus"
            >
              Eşiği kaydet
            </button>
          </div>
        </section>

        <section className="space-y-3 rounded-xl border border-line-subtle bg-surface p-5">
          <h2 className="text-[13px] font-medium text-ink-primary">Orkestratör bağlantıları</h2>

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

          <pre className="overflow-x-auto rounded-lg border border-line-subtle bg-code p-3 font-mono text-[12px] text-ink-secondary">
            {`pip install pipeguard-airflow\n# POST /api/v1/webhooks/airflow  (Header: X-PipeGuard-Key)`}
          </pre>
        </section>
      </div>
    </div>
  );
}
