import {
  Activity,
  FileCode2,
  Network,
  PanelLeftClose,
  PanelLeftOpen,
  SlidersHorizontal,
} from 'lucide-react';
import { useState } from 'react';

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
  const [expanded, setExpanded] = useState(false);

  return (
    <nav
      aria-label="Ana gezinme"
      className={`flex shrink-0 flex-col border-r border-line-subtle bg-canvas ${
        expanded ? 'w-56' : 'w-12'
      }`}
    >
      <div
        className={`flex h-[52px] shrink-0 items-center border-b border-line-subtle bg-surface ${
          expanded ? 'justify-between px-3' : 'justify-center'
        }`}
      >
        {expanded && <span className="text-[12px] font-medium text-ink-muted">Menü</span>}
        <button
          type="button"
          title={expanded ? 'Yan menüyü daralt' : 'Yan menüyü genişlet'}
          aria-label={expanded ? 'Yan menüyü daralt' : 'Yan menüyü genişlet'}
          aria-expanded={expanded}
          onClick={() => setExpanded((prev) => !prev)}
          className="flex h-8 w-8 items-center justify-center rounded-lg text-ink-muted transition-colors hover:bg-elevated hover:text-ink-primary focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-line-focus"
        >
          {expanded ? (
            <PanelLeftClose className="h-4 w-4" strokeWidth={1.5} />
          ) : (
            <PanelLeftOpen className="h-4 w-4" strokeWidth={1.5} />
          )}
        </button>
      </div>

      <div className={`flex flex-1 flex-col gap-1 py-3 ${expanded ? 'px-2' : 'items-center'}`}>
        {ITEMS.map(({ id, label, Icon }) => {
          const active = activeTab === id;
          return (
            <button
              key={id}
              type="button"
              title={expanded ? undefined : label}
              aria-label={label}
              aria-current={active ? 'page' : undefined}
              onClick={() => onSelect(id)}
              className={`flex h-9 items-center rounded-lg transition-colors focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-line-focus ${
                expanded ? 'w-full justify-start gap-2.5 px-2.5 text-left' : 'w-9 justify-center'
              } ${
                active
                  ? 'bg-elevated text-ink-primary'
                  : 'text-ink-muted hover:bg-elevated/60 hover:text-ink-secondary'
              }`}
            >
              <Icon className="h-4 w-4 shrink-0" strokeWidth={1.5} />
              {expanded && (
                <span className={`truncate text-[13px] ${active ? 'font-medium' : 'font-normal'}`}>
                  {label}
                </span>
              )}
            </button>
          );
        })}
      </div>
    </nav>
  );
}
