import { Plus } from 'lucide-react';
import type { AutonomyMode } from '../types/pipeguard';

interface TopBarProps {
  autonomyMode: AutonomyMode;
  wsConnected: boolean;
  onModeChange: (mode: AutonomyMode) => void;
  onOpenPolicy: () => void;
}

const MODES: Array<{ id: AutonomyMode; label: string; dotClass: string }> = [
  { id: 'SHADOW', label: 'Shadow', dotClass: 'bg-ink-secondary' },
  { id: 'COPILOT', label: 'Copilot', dotClass: 'bg-ink-primary' },
  { id: 'AUTOPILOT', label: 'Autopilot', dotClass: 'bg-signal-positive' },
];

export function TopBar({
  autonomyMode,
  wsConnected,
  onModeChange,
  onOpenPolicy,
}: TopBarProps) {
  return (
    <div className="shrink-0">
      <header className="flex h-[52px] items-center justify-between gap-4 border-b border-line-subtle bg-surface px-5">
        <div className="flex items-center gap-6">
          <span className="text-[15px] font-semibold tracking-[-0.015em] text-ink-primary">
            PipeGuard
          </span>

          <div
            role="radiogroup"
            aria-label="Otonomi modu"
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

        <div className="flex items-center gap-4">
          <div className="flex items-center gap-2 text-[12px] text-ink-muted">
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                wsConnected ? 'bg-signal-positive' : 'bg-signal-attention'
              }`}
            />
            <span>{wsConnected ? 'Bağlı' : 'Yeniden bağlanıyor'}</span>
          </div>

          <button
            type="button"
            onClick={onOpenPolicy}
            className="flex h-8 items-center gap-1.5 rounded-lg border border-line-default bg-elevated px-3 text-[13px] font-medium text-ink-primary transition-colors hover:border-line-focus focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-line-focus"
          >
            <Plus className="h-3.5 w-3.5 text-ink-secondary" strokeWidth={1.5} />
            <span>Yeni kural</span>
          </button>
        </div>
      </header>

      {autonomyMode === 'SHADOW' && (
        <div className="flex h-8 items-center border-b border-line-subtle bg-elevated px-5 text-[12px] text-ink-secondary">
          Gölge mod: kararlar kaydediliyor, görevlere ve Git&apos;e dokunulmuyor.
        </div>
      )}
    </div>
  );
}
