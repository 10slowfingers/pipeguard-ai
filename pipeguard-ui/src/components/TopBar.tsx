import { Plus } from 'lucide-react';
import { type Locale, useI18n } from '../i18n';
import type { AutonomyMode } from '../types/pipeguard';

interface TopBarProps {
  autonomyMode: AutonomyMode;
  wsConnected: boolean;
  onModeChange: (mode: AutonomyMode) => void;
  onOpenPolicy: () => void;
  onLocaleChange?: (locale: Locale) => void;
}

const MODES: Array<{ id: AutonomyMode; label: string; dotClass: string }> = [
  { id: 'SHADOW', label: 'Shadow', dotClass: 'bg-ink-secondary' },
  { id: 'COPILOT', label: 'Copilot', dotClass: 'bg-ink-primary' },
  { id: 'AUTOPILOT', label: 'Autopilot', dotClass: 'bg-signal-positive' },
];

const LOCALES: Array<{ id: Locale; label: string }> = [
  { id: 'en', label: 'EN' },
  { id: 'tr', label: 'TR' },
];

export function TopBar({
  autonomyMode,
  wsConnected,
  onModeChange,
  onOpenPolicy,
  onLocaleChange,
}: TopBarProps) {
  const { locale, setLocale, t } = useI18n();

  const handleLocale = (next: Locale) => {
    if (next === locale) return;
    setLocale(next);
    onLocaleChange?.(next);
  };

  return (
    <div className="shrink-0">
      <header className="flex h-[52px] items-center justify-between gap-4 border-b border-line-subtle bg-surface px-5">
        <div className="flex items-center gap-6">
          <span className="text-[15px] font-semibold tracking-[-0.015em] text-ink-primary">
            PipeGuard
          </span>

          <div
            role="radiogroup"
            aria-label={t('topbar.autonomyAria')}
            className="flex items-center rounded-lg border border-line-subtle bg-canvas p-0.5"
          >
            {MODES.map(({ id, label, dotClass }) => {
              const active = autonomyMode === id;
              return (
                <button
                  key={id}
                  type="button"
                  role="radio"
                  aria-checked={active}
                  onClick={() => onModeChange(id)}
                  className={`flex h-7 items-center gap-2 rounded-md px-3 text-[13px] transition-colors focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-line-focus ${
                    active
                      ? 'bg-elevated font-medium text-ink-primary'
                      : 'text-ink-muted hover:text-ink-secondary'
                  }`}
                >
                  {active && <span className={`h-1.5 w-1.5 rounded-full ${dotClass}`} />}
                  {label}
                </button>
              );
            })}
          </div>
        </div>

        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2 text-[12px] text-ink-muted">
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                wsConnected ? 'bg-signal-positive' : 'bg-signal-attention'
              }`}
            />
            <span>{wsConnected ? t('topbar.connected') : t('topbar.reconnecting')}</span>
          </div>

          <div
            role="radiogroup"
            aria-label={t('topbar.languageAria')}
            className="flex items-center rounded-lg border border-line-subtle bg-canvas p-0.5 font-mono text-[11px]"
          >
            {LOCALES.map(({ id, label }) => {
              const active = locale === id;
              return (
                <button
                  key={id}
                  type="button"
                  role="radio"
                  aria-checked={active}
                  onClick={() => handleLocale(id)}
                  className={`h-6 rounded-md px-2 transition-colors focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-line-focus ${
                    active
                      ? 'bg-elevated font-medium text-ink-primary'
                      : 'text-ink-muted hover:text-ink-secondary'
                  }`}
                >
                  {label}
                </button>
              );
            })}
          </div>

          <button
            type="button"
            onClick={onOpenPolicy}
            className="flex h-8 items-center gap-1.5 rounded-lg border border-line-default bg-elevated px-3 text-[13px] font-medium text-ink-primary transition-[colors,transform] duration-150 hover:border-line-focus active:scale-[0.98] focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-line-focus"
          >
            <Plus className="h-3.5 w-3.5 text-ink-secondary" strokeWidth={1.5} />
            <span>{t('topbar.newRule')}</span>
          </button>
        </div>
      </header>

      {autonomyMode === 'SHADOW' && (
        <div className="pg-animate-bar flex h-8 items-center border-b border-line-subtle bg-elevated px-5 text-[12px] text-ink-secondary">
          {t('topbar.shadowNotice')}
        </div>
      )}
    </div>
  );
}
