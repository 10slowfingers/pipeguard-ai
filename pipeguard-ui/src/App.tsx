import { useEffect, useMemo, useState } from 'react';
import { DecisionLedger } from './components/DecisionLedger';
import { EventInspector } from './components/EventInspector';
import { IntegrationsView } from './components/IntegrationsView';
import { PolicyDrawer } from './components/PolicyDrawer';
import { RelateGraphView } from './components/RelateGraphView';
import { ShadowAuditView } from './components/ShadowAuditView';
import { SideRail, type NavTab } from './components/SideRail';
import { TelemetryStrip } from './components/TelemetryStrip';
import { TopBar } from './components/TopBar';
import { usePipeGuard } from './hooks/usePipeGuard';

export function App() {
  const { state, actions } = usePipeGuard();
  const [activeTab, setActiveTab] = useState<NavTab>('stream');
  const [policyOpen, setPolicyOpen] = useState(false);
  const [sidebarExpanded, setSidebarExpanded] = useState(false);

  const selectedRecord = useMemo(
    () =>
      state.records.find((r) => r.decision.decision_id === state.selectedDecisionId) ??
      state.records[0] ??
      null,
    [state.records, state.selectedDecisionId],
  );

  const { selectDecision } = actions;

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const inInput =
        target?.tagName === 'INPUT' ||
        target?.tagName === 'TEXTAREA' ||
        target?.isContentEditable;

      if (e.key === 'Escape') {
        setPolicyOpen(false);
        return;
      }
      if (inInput) return;

      if (e.key === 'p' || e.key === 'P') {
        e.preventDefault();
        setPolicyOpen(true);
        return;
      }

      if (
        activeTab === 'stream' &&
        state.records.length > 0 &&
        ['j', 'J', 'k', 'K', 'ArrowDown', 'ArrowUp'].includes(e.key)
      ) {
        e.preventDefault();
        const idx = state.records.findIndex(
          (r) => r.decision.decision_id === selectedRecord?.decision.decision_id,
        );
        const delta = e.key === 'j' || e.key === 'J' || e.key === 'ArrowDown' ? 1 : -1;
        const nextIdx = Math.max(0, Math.min(state.records.length - 1, (idx < 0 ? 0 : idx) + delta));
        selectDecision(state.records[nextIdx].decision.decision_id);
      }
    };

    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [activeTab, state.records, selectedRecord, selectDecision]);

  const selectedDecisionId = selectedRecord?.decision.decision_id ?? null;

  return (
    <div
      className="pg-shell-grid grid h-screen overflow-hidden bg-canvas text-ink-primary"
      style={{
        gridTemplateColumns: sidebarExpanded ? '224px minmax(0, 1fr)' : '48px minmax(0, 1fr)',
      }}
    >
      <SideRail
        activeTab={activeTab}
        onSelect={setActiveTab}
        expanded={sidebarExpanded}
        onToggleExpanded={() => setSidebarExpanded((prev) => !prev)}
      />

      <div className="flex min-w-0 flex-col overflow-hidden">
        <TopBar
          autonomyMode={state.autonomyMode}
          wsConnected={state.wsConnected}
          onModeChange={(mode) => void actions.setAutonomy(mode)}
          onOpenPolicy={() => setPolicyOpen(true)}
          onLocaleChange={(loc) => void actions.syncLocale(loc)}
        />

        {activeTab === 'stream' && (
          <div key="stream" className="pg-animate-view flex min-h-0 flex-1 flex-col">
            <TelemetryStrip metrics={state.metrics} autonomyMode={state.autonomyMode} />
            <main className="flex min-h-0 flex-1 flex-col lg:flex-row">
              <DecisionLedger
                records={state.records}
                patchesByDecisionId={state.patchesByDecisionId}
                selectedDecisionId={selectedDecisionId}
                bufferedCount={state.bufferedRecords.length}
                onSelect={actions.selectDecision}
                onFlushBuffer={actions.flushBuffer}
                onScrollLockChange={actions.setScrollLocked}
                onGoToIntegrations={() => setActiveTab('integrations')}
              />
              <EventInspector
                record={selectedRecord}
                patch={selectedDecisionId ? state.patchesByDecisionId[selectedDecisionId] : undefined}
                patchStage={selectedDecisionId ? state.patchStages[selectedDecisionId] : undefined}
                autonomyMode={state.autonomyMode}
                confidenceThreshold={state.confidenceThreshold}
                fetchLineage={actions.fetchLineage}
                fetchModelContext={actions.fetchModelContext}
                onApproveDecision={(id) => void actions.approveDecision(id)}
                onRejectDecision={(id) => void actions.rejectDecision(id)}
                onOpenPR={(id) => void actions.openPatchPR(id)}
                onRejectPatch={(id, reason) => void actions.rejectPatch(id, reason)}
              />
            </main>
          </div>
        )}

        {activeTab === 'graph' && (
          <div key="graph" className="pg-animate-view flex min-h-0 flex-1 flex-col">
            <RelateGraphView
              fetchOverview={actions.fetchGraphOverview}
              fetchModelContext={actions.fetchModelContext}
              askGraph={actions.askGraph}
            />
          </div>
        )}

        {activeTab === 'shadow' && (
          <div key="shadow" className="pg-animate-view flex min-h-0 flex-1 flex-col">
            <ShadowAuditView shadowReport={state.shadowReport} auditLogs={state.auditLogs} />
          </div>
        )}

        {activeTab === 'integrations' && (
          <div key="integrations" className="pg-animate-view flex min-h-0 flex-1 flex-col">
            <IntegrationsView
              providers={state.providers}
              integrations={state.integrations}
              confidenceThreshold={state.confidenceThreshold}
              onSwitchProvider={(id) => void actions.switchProvider(id)}
              onSimulateCalibration={actions.simulateCalibration}
              onSaveThreshold={(t) => void actions.setAutonomy(state.autonomyMode, t)}
            />
          </div>
        )}
      </div>

      <PolicyDrawer
        open={policyOpen}
        policies={state.policies}
        onClose={() => setPolicyOpen(false)}
        onPreview={actions.previewPolicy}
        onCreate={actions.createPolicy}
        onMerge={(id) => void actions.mergePolicy(id)}
      />
    </div>
  );
}
