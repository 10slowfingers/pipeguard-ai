import { useEffect, useState } from 'react';
import { useI18n } from '../i18n';
import type {
  AutonomyMode,
  CodeRepairPatch,
  EventDecisionRecord,
  LineageGraph,
  RelateModelContext,
} from '../types/pipeguard';
import { CostFormulaInspector } from './CostFormulaInspector';
import { RepairDiffInspector } from './RepairDiffInspector';

interface EventInspectorProps {
  record: EventDecisionRecord | null;
  patch: CodeRepairPatch | undefined;
  patchStage: 'GENERATING' | 'VERIFYING' | undefined;
  autonomyMode: AutonomyMode;
  confidenceThreshold: number;
  fetchLineage: (modelName: string) => Promise<LineageGraph>;
  fetchModelContext?: (modelName: string) => Promise<RelateModelContext>;
  onApproveDecision: (decisionId: string) => void;
  onRejectDecision: (decisionId: string) => void;
  onOpenPR: (patchId: string) => void;
  onRejectPatch: (patchId: string, reason?: string) => void;
}

export function EventInspector({
  record,
  patch,
  patchStage,
  autonomyMode,
  confidenceThreshold,
  fetchLineage,
  fetchModelContext,
  onApproveDecision,
  onRejectDecision,
  onOpenPR,
  onRejectPatch,
}: EventInspectorProps) {
  const { t } = useI18n();
  const [lineage, setLineage] = useState<LineageGraph | null>(null);
  const [modelContext, setModelContext] = useState<RelateModelContext | null>(null);
  const modelName = record?.event.dbt_model ?? null;

  useEffect(() => {
    if (!modelName) {
      setLineage(null);
      setModelContext(null);
      return;
    }
    let cancelled = false;
    fetchLineage(modelName)
      .then((g) => {
        if (!cancelled) setLineage(g);
      })
      .catch(() => {
        if (!cancelled) setLineage(null);
      });
    if (fetchModelContext) {
      fetchModelContext(modelName)
        .then((ctx) => {
          if (!cancelled) setModelContext(ctx);
        })
        .catch(() => {
          if (!cancelled) setModelContext(null);
        });
    } else {
      setModelContext(null);
    }
    return () => {
      cancelled = true;
    };
  }, [modelName, fetchLineage, fetchModelContext]);

  if (!record) {
    return (
      <aside className="flex w-[46%] shrink-0 items-center justify-center bg-surface p-6 text-[13px] text-ink-muted">
        {t('inspector.empty')}
      </aside>
    );
  }

  const isRepair = record.decision.action === 'REPAIR_CODE' || Boolean(patch) || Boolean(patchStage);

  return (
    <aside className="flex min-h-0 w-[46%] shrink-0 flex-col bg-surface">
      {isRepair ? (
        <RepairDiffInspector
          patch={patch}
          stage={patchStage}
          autonomyMode={autonomyMode}
          lineage={lineage}
          activeModel={modelName}
          onOpenPR={onOpenPR}
          onReject={onRejectPatch}
        />
      ) : (
        <CostFormulaInspector
          record={record}
          confidenceThreshold={confidenceThreshold}
          lineage={lineage}
          modelContext={modelContext}
          onApprove={onApproveDecision}
          onReject={onRejectDecision}
        />
      )}
    </aside>
  );
}
