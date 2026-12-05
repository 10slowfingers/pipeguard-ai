import { ArrowRight } from 'lucide-react';
import type { LineageGraph } from '../types/pipeguard';

interface LineageBreadcrumbProps {
  lineage: LineageGraph | null;
  activeModel: string | null;
}

export function LineageBreadcrumb({ lineage, activeModel }: LineageBreadcrumbProps) {
  if (!lineage || lineage.nodes.length === 0) {
    return (
      <div className="space-y-2">
        <h3 className="text-[12px] font-medium text-ink-muted">Veri soyu (manifest.json)</h3>
        <p className="text-[12px] text-ink-muted">Bu görev için lineage kaydı bulunmuyor.</p>
      </div>
    );
  }

  // Order upstream -> target -> downstream using simple edge in-degree sort
  const inDegree = new Map<string, number>();
  for (const n of lineage.nodes) inDegree.set(n.id, 0);
  for (const e of lineage.edges) {
    inDegree.set(e.target_node, (inDegree.get(e.target_node) ?? 0) + 1);
  }
  const ordered = [...lineage.nodes].sort(
    (a, b) => (inDegree.get(a.id) ?? 0) - (inDegree.get(b.id) ?? 0),
  );

  return (
    <div className="space-y-2">
      <h3 className="text-[12px] font-medium text-ink-muted">Veri soyu (manifest.json)</h3>
      <div className="flex flex-wrap items-center gap-2 rounded-lg border border-line-subtle bg-code px-3 py-2.5">
        {ordered.map((node, idx) => {
          const isCurrent = node.id === activeModel;
          return (
            <div key={node.id} className="flex items-center gap-2">
              {idx > 0 && <ArrowRight className="h-3.5 w-3.5 text-ink-muted" strokeWidth={1.5} />}
              <span
                className={`font-mono text-[12px] ${
                  isCurrent
                    ? 'font-medium text-ink-primary underline decoration-line-focus underline-offset-4'
                    : 'text-ink-secondary'
                }`}
              >
                {node.id}
              </span>
              {node.inherited_from && isCurrent && (
                <span className="font-mono text-[11px] text-signal-attentionInk">
                  ↳ {node.criticality} ({node.inherited_from})
                </span>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
