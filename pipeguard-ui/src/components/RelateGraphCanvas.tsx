import { useMemo } from 'react';
import { useI18n } from '../i18n';
import type { RelateGraphNode, RelateModelContext } from '../types/pipeguard';

interface RelateTopologyGraphProps {
  nodes: RelateGraphNode[];
  edges: Array<{ source: string; target: string; rel_type: string }>;
  selectedModel: string | null;
  blastRadiusModels: Set<string>;
  feedbackModels: Set<string>;
  onSelectModel: (modelId: string) => void;
}

interface PositionedNode {
  node: RelateGraphNode;
  x: number;
  y: number;
  col: number;
}

const VIEW_W = 704;
const NODE_W = 192;
const NODE_H = 48;
const COL_X = [16, 256, 496] as const;
const HEADER_H = 36;
const ROW_STEP = 56;
const GROUP_GAP = 16;
const BOTTOM_PAD = 16;

function colIndex(nodeType: string): number {
  if (nodeType === 'source') return 0;
  if (nodeType === 'mart') return 2;
  return 1;
}

function truncate(text: string, max: number): string {
  return text.length > max ? `${text.slice(0, max - 1)}…` : text;
}

function buildLayeredLayout(
  nodes: RelateGraphNode[],
  edges: Array<{ source: string; target: string }>,
): { positioned: Map<string, PositionedNode>; height: number } {
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const adj = new Map<string, Set<string>>();
  for (const n of nodes) adj.set(n.id, new Set());
  for (const e of edges) {
    if (byId.has(e.source) && byId.has(e.target)) {
      adj.get(e.source)?.add(e.target);
      adj.get(e.target)?.add(e.source);
    }
  }

  const visited = new Set<string>();
  const components: RelateGraphNode[][] = [];
  for (const n of nodes) {
    if (visited.has(n.id)) continue;
    const comp: RelateGraphNode[] = [];
    const queue = [n.id];
    visited.add(n.id);
    while (queue.length > 0) {
      const curr = queue.shift()!;
      const item = byId.get(curr);
      if (item) comp.push(item);
      for (const nxt of adj.get(curr) ?? []) {
        if (!visited.has(nxt)) {
          visited.add(nxt);
          queue.push(nxt);
        }
      }
    }
    components.push(comp);
  }

  components.sort((a, b) => {
    const maxCostA = Math.max(...a.map((n) => n.breach_cost_per_hour), 0);
    const maxCostB = Math.max(...b.map((n) => n.breach_cost_per_hour), 0);
    if (maxCostB !== maxCostA) return maxCostB - maxCostA;
    if (b.length !== a.length) return b.length - a.length;
    return (a[0]?.id ?? '').localeCompare(b[0]?.id ?? '');
  });

  const positioned = new Map<string, PositionedNode>();
  let cursorY = HEADER_H;

  for (const comp of components) {
    const cols: [RelateGraphNode[], RelateGraphNode[], RelateGraphNode[]] = [[], [], []];
    for (const n of comp) {
      cols[colIndex(n.node_type)].push(n);
    }
    for (const c of cols) {
      c.sort(
        (a, b) =>
          b.breach_cost_per_hour - a.breach_cost_per_hour || a.id.localeCompare(b.id),
      );
    }

    const maxRows = Math.max(1, cols[0].length, cols[1].length, cols[2].length);
    const compHeight = maxRows * ROW_STEP - 8;

    cols.forEach((colNodes, cIdx) => {
      if (colNodes.length === 0) return;
      const colHeight = colNodes.length * ROW_STEP - 8;
      const startY = cursorY + Math.round((compHeight - colHeight) / 2);
      colNodes.forEach((node, rIdx) => {
        positioned.set(node.id, {
          node,
          x: COL_X[cIdx],
          y: startY + rIdx * ROW_STEP,
          col: cIdx,
        });
      });
    });

    cursorY += compHeight + GROUP_GAP;
  }

  const height = Math.max(140, cursorY - GROUP_GAP + BOTTOM_PAD);
  return { positioned, height };
}

export function RelateTopologyGraph({
  nodes,
  edges,
  selectedModel,
  blastRadiusModels,
  feedbackModels,
  onSelectModel,
}: RelateTopologyGraphProps) {
  const { t } = useI18n();
  const { positioned, height } = useMemo(() => buildLayeredLayout(nodes, edges), [nodes, edges]);

  const upstreamOfSelected = useMemo(() => {
    const set = new Set<string>();
    if (!selectedModel) return set;
    for (const e of edges) {
      if (e.target === selectedModel) set.add(e.source);
    }
    return set;
  }, [edges, selectedModel]);

  if (nodes.length === 0) {
    return (
      <p className="rounded-lg border border-line-subtle bg-code px-4 py-6 text-center text-[12px] text-ink-muted">
        {t('graph.emptyModels')}
      </p>
    );
  }

  const validEdges = edges.filter((e) => positioned.has(e.source) && positioned.has(e.target));
  const colLabels = [t('graph.colSources'), t('graph.colStaging'), t('graph.colMarts')] as const;
  const perHour = t('cost.perHour');

  return (
    <div className="max-h-[560px] overflow-y-auto rounded-lg border border-line-subtle bg-code">
      <svg
        role="img"
        aria-label={t('graph.svgTopologyAria')}
        viewBox={`0 0 ${VIEW_W} ${height}`}
        className="block h-auto w-full select-none"
      >
        <defs>
          <marker
            id="pg-arrow-muted"
            viewBox="0 0 8 8"
            refX="7"
            refY="4"
            markerWidth="6"
            markerHeight="6"
            orient="auto"
          >
            <path d="M 0 1 L 7 4 L 0 7 z" fill="#3A3A42" />
          </marker>
          <marker
            id="pg-arrow-upstream"
            viewBox="0 0 8 8"
            refX="7"
            refY="4"
            markerWidth="6"
            markerHeight="6"
            orient="auto"
          >
            <path d="M 0 1 L 7 4 L 0 7 z" fill="#63636B" />
          </marker>
          <marker
            id="pg-arrow-blast"
            viewBox="0 0 8 8"
            refX="7"
            refY="4"
            markerWidth="6"
            markerHeight="6"
            orient="auto"
          >
            <path d="M 0 1 L 7 4 L 0 7 z" fill="#E5A00D" />
          </marker>
        </defs>

        <line x1="232" y1="8" x2="232" y2={height - 8} stroke="#1F1F23" strokeDasharray="3 4" />
        <line x1="472" y1="8" x2="472" y2={height - 8} stroke="#1F1F23" strokeDasharray="3 4" />

        {colLabels.map((label, idx) => (
          <text
            key={label}
            x={COL_X[idx] + 2}
            y={22}
            fill="#63636B"
            fontSize="11"
            fontWeight="500"
            fontFamily="Inter, -apple-system, sans-serif"
          >
            {label}
          </text>
        ))}

        {validEdges
          .map((edge) => {
            const src = positioned.get(edge.source)!;
            const dst = positioned.get(edge.target)!;
            const highlighted = Boolean(
              selectedModel &&
                (edge.source === selectedModel || blastRadiusModels.has(edge.source)) &&
                blastRadiusModels.has(edge.target),
            );
            const isUpstream = Boolean(selectedModel && edge.target === selectedModel);
            return { edge, src, dst, highlighted, isUpstream };
          })
          .sort((a, b) => Number(a.highlighted) - Number(b.highlighted))
          .map(({ edge, src, dst, highlighted, isUpstream }) => {
            const x1 = src.x + NODE_W;
            const y1 = src.y + NODE_H / 2;
            const x2 = dst.x - 3;
            const y2 = dst.y + NODE_H / 2;
            const dx = Math.max(24, (x2 - x1) * 0.48);
            const d = `M ${x1} ${y1} C ${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}`;

            const stroke = highlighted ? '#E5A00D' : isUpstream ? '#63636B' : '#2C2C32';
            const strokeWidth = highlighted ? 2 : isUpstream ? 1.5 : 1.25;
            const opacity = highlighted ? 1 : isUpstream ? 0.9 : selectedModel ? 0.4 : 0.85;
            const markerEnd = highlighted
              ? 'url(#pg-arrow-blast)'
              : isUpstream
                ? 'url(#pg-arrow-upstream)'
                : 'url(#pg-arrow-muted)';

            return (
              <path
                key={`${edge.source}->${edge.target}`}
                data-edge={`${edge.source}->${edge.target}`}
                data-highlighted={highlighted ? 'true' : 'false'}
                d={d}
                fill="none"
                stroke={stroke}
                strokeWidth={strokeWidth}
                opacity={opacity}
                markerEnd={markerEnd}
                className="pg-svg-edge"
              />
            );
          })}

        {Array.from(positioned.values()).map(({ node, x, y }) => {
          const isSelected = selectedModel === node.id;
          const isDownstream = blastRadiusModels.has(node.id);
          const isUpstream = upstreamOfSelected.has(node.id);
          const hasFeedback = feedbackModels.has(node.id);
          const dimmed = Boolean(selectedModel && !isSelected && !isDownstream && !isUpstream);

          const fill = isSelected || isDownstream ? '#17171A' : '#111113';
          const stroke = isSelected
            ? '#10B981'
            : isDownstream
              ? '#E5A00D'
              : isUpstream
                ? '#4A4A54'
                : '#1F1F23';
          const strokeWidth = isSelected ? 1.75 : isDownstream ? 1.5 : 1;

          return (
            <g
              key={node.id}
              role="button"
              tabIndex={0}
              aria-label={`${node.id} ${node.tier} $${node.breach_cost_per_hour.toLocaleString('en-US')}${perHour}`}
              onClick={() => onSelectModel(node.id)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault();
                  onSelectModel(node.id);
                }
              }}
              className="pg-svg-node cursor-pointer focus:outline-none"
              opacity={dimmed ? 0.48 : 1}
            >
              <title>
                {`${node.id} (${node.node_type}) · ${node.tier} · $${node.breach_cost_per_hour.toLocaleString('en-US')}${perHour}`}
              </title>
              <rect
                x={x}
                y={y}
                width={NODE_W}
                height={NODE_H}
                rx={8}
                fill={fill}
                stroke={stroke}
                strokeWidth={strokeWidth}
                className="pg-svg-rect"
              />
              {(isSelected || isDownstream) && (
                <rect
                  x={x + 1}
                  y={y + 8}
                  width={3}
                  height={NODE_H - 16}
                  rx={1.5}
                  fill={isSelected ? '#10B981' : '#E5A00D'}
                />
              )}
              <text
                x={x + 12}
                y={y + 20}
                fill="#EDEDEF"
                fontSize="11.5"
                fontWeight="500"
                fontFamily="JetBrains Mono, ui-monospace, monospace"
              >
                {truncate(node.id, 22)}
              </text>
              <text
                x={x + 12}
                y={y + 37}
                fill={isDownstream ? '#F5B841' : '#9B9BA3'}
                fontSize="10.5"
                fontFamily="JetBrains Mono, ui-monospace, monospace"
              >
                {`${node.tier} · $${node.breach_cost_per_hour.toLocaleString('en-US')}${perHour}`}
              </text>
              {hasFeedback && (
                <circle cx={x + NODE_W - 10} cy={y + 11} r={3.5} fill="#E5A00D">
                  <title>{t('graph.feedbackTooltip')}</title>
                </circle>
              )}
            </g>
          );
        })}
      </svg>
    </div>
  );
}

interface RelateContextChainProps {
  context: RelateModelContext;
}

export function RelateContextChain({ context }: RelateContextChainProps) {
  const { t } = useI18n();
  const feedbackCount = context.repair_memory.operator_feedback.length;
  const verifiedCount = context.repair_memory.verified_repairs.length;
  const patchCount = Math.max(verifiedCount, feedbackCount);
  const policyCount = context.policies.length;
  const downstreamCount = context.blast_radius.downstream_count;
  const exposureUsd = context.blast_radius.total_blast_radius_usd_per_hr;
  const perHour = t('cost.perHour');

  const hasFeedback = feedbackCount > 0;
  const hasPatches = patchCount > 0;
  const hasPolicies = policyCount > 0;
  const hasDownstream = downstreamCount > 0;

  return (
    <div className="rounded-lg border border-line-subtle bg-code p-2.5">
      <svg
        role="img"
        aria-label={t('graph.svgChainAria')}
        viewBox="0 0 568 132"
        className="block h-auto w-full select-none"
      >
        <defs>
          <marker
            id="pg-chain-muted"
            viewBox="0 0 8 8"
            refX="7"
            refY="4"
            markerWidth="5.5"
            markerHeight="5.5"
            orient="auto"
          >
            <path d="M 0 1 L 7 4 L 0 7 z" fill="#4A4A54" />
          </marker>
          <marker
            id="pg-chain-amber"
            viewBox="0 0 8 8"
            refX="7"
            refY="4"
            markerWidth="5.5"
            markerHeight="5.5"
            orient="auto"
          >
            <path d="M 0 1 L 7 4 L 0 7 z" fill="#E5A00D" />
          </marker>
          <marker
            id="pg-chain-emerald"
            viewBox="0 0 8 8"
            refX="7"
            refY="4"
            markerWidth="5.5"
            markerHeight="5.5"
            orient="auto"
          >
            <path d="M 0 1 L 7 4 L 0 7 z" fill="#10B981" />
          </marker>
        </defs>

        <path
          d="M 112 33 L 165 33"
          fill="none"
          stroke={hasFeedback ? '#E5A00D' : '#2C2C32'}
          strokeWidth={hasFeedback ? 1.75 : 1.25}
          markerEnd={hasFeedback ? 'url(#pg-chain-amber)' : 'url(#pg-chain-muted)'}
          className="pg-svg-edge"
        />
        <text
          x={139}
          y={25}
          textAnchor="middle"
          fill={hasFeedback ? '#F5B841' : '#63636B'}
          fontSize="9"
          fontFamily="JetBrains Mono, ui-monospace, monospace"
        >
          :REVIEWED
        </text>

        <path
          d="M 264 33 C 292 33, 296 56, 325 56"
          fill="none"
          stroke={hasPatches ? '#10B981' : '#2C2C32'}
          strokeWidth={hasPatches ? 1.75 : 1.25}
          markerEnd={hasPatches ? 'url(#pg-chain-emerald)' : 'url(#pg-chain-muted)'}
          className="pg-svg-edge"
        />
        <text
          x={295}
          y={26}
          textAnchor="middle"
          fill={hasPatches ? '#34D399' : '#63636B'}
          fontSize="9"
          fontFamily="JetBrains Mono, ui-monospace, monospace"
        >
          :MODIFIES
        </text>

        <path
          d="M 264 99 C 292 99, 296 76, 325 76"
          fill="none"
          stroke={hasPolicies ? '#E5A00D' : '#2C2C32'}
          strokeWidth={hasPolicies ? 1.75 : 1.25}
          markerEnd={hasPolicies ? 'url(#pg-chain-amber)' : 'url(#pg-chain-muted)'}
          className="pg-svg-edge"
        />
        <text
          x={295}
          y={114}
          textAnchor="middle"
          fill={hasPolicies ? '#F5B841' : '#63636B'}
          fontSize="9"
          fontFamily="JetBrains Mono, ui-monospace, monospace"
        >
          :GOVERNS
        </text>

        <path
          d="M 436 66 L 477 66"
          fill="none"
          stroke={hasDownstream ? '#E5A00D' : '#2C2C32'}
          strokeWidth={hasDownstream ? 1.75 : 1.25}
          markerEnd={hasDownstream ? 'url(#pg-chain-amber)' : 'url(#pg-chain-muted)'}
          className="pg-svg-edge"
        />
        <text
          x={457}
          y={57}
          textAnchor="middle"
          fill={hasDownstream ? '#F5B841' : '#63636B'}
          fontSize="9"
          fontFamily="JetBrains Mono, ui-monospace, monospace"
        >
          :FEEDS
        </text>

        <rect
          x={8}
          y={12}
          width={104}
          height={42}
          rx={8}
          fill={hasFeedback ? '#17171A' : '#111113'}
          stroke={hasFeedback ? '#E5A00D' : '#2C2C32'}
          strokeWidth={hasFeedback ? 1.5 : 1}
          className="pg-svg-rect"
        />
        <text
          x={18}
          y={29}
          fill="#EDEDEF"
          fontSize="11"
          fontWeight="500"
          fontFamily="JetBrains Mono, ui-monospace, monospace"
        >
          :Feedback
        </text>
        <text
          x={18}
          y={44}
          fill={hasFeedback ? '#F5B841' : '#63636B'}
          fontSize="10"
          fontFamily="JetBrains Mono, ui-monospace, monospace"
        >
          {t('graph.chainRecords', { count: feedbackCount })}
        </text>

        <rect
          x={168}
          y={12}
          width={96}
          height={42}
          rx={8}
          fill={hasPatches ? '#17171A' : '#111113'}
          stroke={hasPatches ? '#10B981' : '#2C2C32'}
          strokeWidth={hasPatches ? 1.5 : 1}
          className="pg-svg-rect"
        />
        <text
          x={178}
          y={29}
          fill="#EDEDEF"
          fontSize="11"
          fontWeight="500"
          fontFamily="JetBrains Mono, ui-monospace, monospace"
        >
          :Patch
        </text>
        <text
          x={178}
          y={44}
          fill={hasPatches ? '#34D399' : '#63636B'}
          fontSize="10"
          fontFamily="JetBrains Mono, ui-monospace, monospace"
        >
          {t('graph.chainPatches', { count: patchCount })}
        </text>

        <rect
          x={168}
          y={78}
          width={96}
          height={42}
          rx={8}
          fill={hasPolicies ? '#17171A' : '#111113'}
          stroke={hasPolicies ? '#E5A00D' : '#2C2C32'}
          strokeWidth={hasPolicies ? 1.5 : 1}
          className="pg-svg-rect"
        />
        <text
          x={178}
          y={95}
          fill="#EDEDEF"
          fontSize="11"
          fontWeight="500"
          fontFamily="JetBrains Mono, ui-monospace, monospace"
        >
          :Policy
        </text>
        <text
          x={178}
          y={110}
          fill={hasPolicies ? '#F5B841' : '#63636B'}
          fontSize="10"
          fontFamily="JetBrains Mono, ui-monospace, monospace"
        >
          {t('graph.chainRules', { count: policyCount })}
        </text>

        <rect
          x={328}
          y={42}
          width={108}
          height={48}
          rx={8}
          fill="#17171A"
          stroke="#10B981"
          strokeWidth={1.75}
          className="pg-svg-rect"
        />
        <text
          x={338}
          y={61}
          fill="#34D399"
          fontSize="10"
          fontFamily="JetBrains Mono, ui-monospace, monospace"
        >
          :Model
        </text>
        <text
          x={338}
          y={78}
          fill="#EDEDEF"
          fontSize="11"
          fontWeight="500"
          fontFamily="JetBrains Mono, ui-monospace, monospace"
        >
          {truncate(context.model, 12)}
        </text>

        <rect
          x={480}
          y={42}
          width={80}
          height={48}
          rx={8}
          fill={hasDownstream ? '#17171A' : '#111113'}
          stroke={hasDownstream ? '#E5A00D' : '#2C2C32'}
          strokeWidth={hasDownstream ? 1.5 : 1}
          className="pg-svg-rect"
        />
        <text
          x={489}
          y={61}
          fill="#EDEDEF"
          fontSize="10.5"
          fontWeight="500"
          fontFamily="JetBrains Mono, ui-monospace, monospace"
        >
          {t('graph.chainTargets', { count: downstreamCount })}
        </text>
        <text
          x={489}
          y={78}
          fill={hasDownstream ? '#F5B841' : '#63636B'}
          fontSize="10"
          fontFamily="JetBrains Mono, ui-monospace, monospace"
        >
          {`$${exposureUsd.toLocaleString('en-US')}${perHour}`}
        </text>
      </svg>
    </div>
  );
}
