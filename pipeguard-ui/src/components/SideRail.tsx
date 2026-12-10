import { Activity, FileCode2, Network, SlidersHorizontal } from 'lucide-react';

export type NavTab = 'stream' | 'graph' | 'shadow' | 'integrations';

interface SideRailProps {
  activeTab: NavTab;
  onSelect: (tab: NavTab) => void;
}

const ITEMS: Array<{ id: NavTab; label: string; Icon: typeof Activity }> = [
  { id: 'stream', label: 'Akış', Icon: Activity },
  { id: 'graph', label: 'Bağlı graf', Icon: Network },
  { id: 'shadow', label: 'Gölge ve denetim', Icon: FileCode2 },
  { id: 'integrations', label: 'Bağlantılar ve modeller', Icon: SlidersHorizontal },
];

export function SideRail({ activeTab, onSelect }: SideRailProps) {
  return (
    <nav
      aria-label="Ana gezinme"
      className="flex w-12 shrink-0 flex-col items-center gap-1 border-r border-line-subtle bg-canvas py-3"
    >
      {ITEMS.map(({ id, label, Icon }) => {
        const active = activeTab === id;
        return (
          <button
            key={id}
            type="button"
            title={label}
            aria-label={label}
            aria-current={active ? 'page' : undefined}
            onClick={() => onSelect(id)}
            className={`flex h-9 w-9 items-center justify-center rounded-lg transition-colors focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-line-focus ${
              active
                ? 'bg-elevated text-ink-primary'
                : 'text-ink-muted hover:bg-elevated/60 hover:text-ink-secondary'
            }`}
          >
            <Icon className="h-4 w-4" strokeWidth={1.5} />
          </button>
        );
      })}
    </nav>
  );
}
