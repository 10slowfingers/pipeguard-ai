import {
  Activity,
  FileCode2,
  Network,
  PanelLeftClose,
  PanelLeftOpen,
  SlidersHorizontal,
} from 'lucide-react';
import { useState } from 'react';
import { type MessageKey, useI18n } from '../i18n';

export type NavTab = 'stream' | 'graph' | 'shadow' | 'integrations';

interface SideRailProps {
  activeTab: NavTab;
  onSelect: (tab: NavTab) => void;
  expanded?: boolean;
  onToggleExpanded?: () => void;
}

const ITEMS: Array<{ id: NavTab; labelKey: MessageKey; Icon: typeof Activity }> = [
  { id: 'stream', labelKey: 'nav.stream', Icon: Activity },
  { id: 'graph', labelKey: 'nav.graph', Icon: Network },
  { id: 'shadow', labelKey: 'nav.shadow', Icon: FileCode2 },
  { id: 'integrations', labelKey: 'nav.integrations', Icon: SlidersHorizontal },
];

export function SideRail({
  activeTab,
  onSelect,
  expanded: controlledExpanded,
  onToggleExpanded,
}: SideRailProps) {
  const { t } = useI18n();
  const [internalExpanded, setInternalExpanded] = useState(false);
  const expanded = controlledExpanded ?? internalExpanded;
  const toggle = onToggleExpanded ?? (() => setInternalExpanded((prev) => !prev));

  return (
    <nav
      aria-label={t('nav.mainAria')}
      className={`flex min-w-0 flex-col overflow-hidden border-r border-line-subtle bg-canvas ${
        controlledExpanded === undefined ? (expanded ? 'w-56 shrink-0' : 'w-12 shrink-0') : 'w-full'
      }`}
    >
      <div className="flex h-[52px] shrink-0 items-center border-b border-line-subtle bg-surface px-2">
        <button
          type="button"
          title={expanded ? t('nav.collapse') : t('nav.expand')}
          aria-label={expanded ? t('nav.collapse') : t('nav.expand')}
          aria-expanded={expanded}
          onClick={toggle}
          className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-ink-muted transition-[colors,transform] duration-150 hover:bg-elevated hover:text-ink-primary active:scale-[0.96] focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-line-focus"
        >
          {expanded ? (
            <PanelLeftClose className="h-4 w-4" strokeWidth={1.5} />
          ) : (
            <PanelLeftOpen className="h-4 w-4" strokeWidth={1.5} />
          )}
        </button>
        {expanded && (
          <span className="pg-animate-label ml-2.5 truncate whitespace-nowrap text-[12px] font-medium text-ink-muted">
            {t('nav.menu')}
          </span>
        )}
      </div>

      <div className="flex flex-1 flex-col gap-1 px-1.5 py-3">
        {ITEMS.map(({ id, labelKey, Icon }) => {
          const active = activeTab === id;
          const label = t(labelKey);
          return (
            <button
              key={id}
              type="button"
              title={expanded ? undefined : label}
              aria-label={label}
              aria-current={active ? 'page' : undefined}
              onClick={() => onSelect(id)}
              className={`flex h-9 w-full items-center rounded-lg px-2.5 text-left transition-colors focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-line-focus ${
                active
                  ? 'bg-elevated text-ink-primary'
                  : 'text-ink-muted hover:bg-elevated/60 hover:text-ink-secondary'
              }`}
            >
              <Icon className="h-4 w-4 shrink-0" strokeWidth={1.5} />
              {expanded && (
                <span
                  className={`pg-animate-label ml-2.5 truncate whitespace-nowrap text-[13px] ${
                    active ? 'font-medium' : 'font-normal'
                  }`}
                >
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
