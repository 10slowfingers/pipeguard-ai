import { useCallback, useEffect, useRef, useState } from 'react';
import type {
  AuditLogEntry,
  AutonomyMode,
  CalibrationSimulation,
  CodeRepairPatch,
  DecisionResult,
  EventDecisionRecord,
  IntegrationItem,
  LineageGraph,
  MetricsSummary,
  PolicyPreviewResponse,
  PolicyProposal,
  ProviderConfig,
  RelateAskResponse,
  RelateGraphOverview,
  RelateModelContext,
  ShadowReport,
  WSEventEnvelope,
} from '../types/pipeguard';

export interface ControlTowerState {
  records: EventDecisionRecord[];
  bufferedRecords: EventDecisionRecord[];
  selectedDecisionId: string | null;
  isScrollLocked: boolean;
  patchesByDecisionId: Record<string, CodeRepairPatch>;
  patchStages: Record<string, 'GENERATING' | 'VERIFYING'>;
  autonomyMode: AutonomyMode;
  confidenceThreshold: number;
  metrics: MetricsSummary;
  providers: ProviderConfig;
  policies: PolicyProposal[];
  policyVersionSha: string;
  integrations: IntegrationItem[];
  shadowReport: ShadowReport | null;
  auditLogs: AuditLogEntry[];
  wsConnected: boolean;
}

const DEFAULT_METRICS: MetricsSummary = {
  saved_compute_usd: 0,
  simulated_saved_usd: 0,
  total_ai_cost_usd: 0,
  zero_output_token_ratio_pct: 100,
  sla_breaches_prevented: 0,
  verified_prs_opened: 0,
  escalated_to_human_count: 0,
  avg_decision_latency_ms: 0,
  pending_approvals_count: 0,
};

const DEFAULT_PROVIDERS: ProviderConfig = {
  decision_provider: 'gemini-decision-1',
  repair_provider: 'openrouter:meta/muse-spark-open',
  local_only_code: false,
  available_repair_providers: [
    {
      id: 'openrouter:meta/muse-spark-open',
      model: 'meta/muse-spark-open',
      local_only_code: false,
      active: true,
    },
    {
      id: 'local:muse-glimmer',
      model: 'muse-glimmer',
      local_only_code: true,
      active: false,
    },
  ],
};

export function initialControlTowerState(): ControlTowerState {
  return {
    records: [],
    bufferedRecords: [],
    selectedDecisionId: null,
    isScrollLocked: false,
    patchesByDecisionId: {},
    patchStages: {},
    autonomyMode: 'COPILOT',
    confidenceThreshold: 0.85,
    metrics: DEFAULT_METRICS,
    providers: DEFAULT_PROVIDERS,
    policies: [],
    policyVersionSha: '',
    integrations: [],
    shadowReport: null,
    auditLogs: [],
    wsConnected: false,
  };
}

export function reduceStreamEnvelope(
  state: ControlTowerState,
  envelope: WSEventEnvelope,
): ControlTowerState {
  switch (envelope.type) {
    case 'decision.created': {
      const rec = envelope.payload as EventDecisionRecord;
      const exists =
        state.records.some((r) => r.decision.decision_id === rec.decision.decision_id) ||
        state.bufferedRecords.some((r) => r.decision.decision_id === rec.decision.decision_id);
      if (exists) return state;

      if (state.isScrollLocked) {
        return { ...state, bufferedRecords: [rec, ...state.bufferedRecords] };
      }
      return {
        ...state,
        records: [rec, ...state.records].slice(0, 200),
        selectedDecisionId: state.selectedDecisionId ?? rec.decision.decision_id,
      };
    }

    case 'decision.updated': {
      const updated = envelope.payload as DecisionResult;
      const patchList = (list: EventDecisionRecord[]) =>
        list.map((r) =>
          r.decision.decision_id === updated.decision_id ? { ...r, decision: updated } : r,
        );
      return {
        ...state,
        records: patchList(state.records),
        bufferedRecords: patchList(state.bufferedRecords),
      };
    }

    case 'patch.generating': {
      const p = envelope.payload as { decision_id: string };
      return {
        ...state,
        patchStages: { ...state.patchStages, [p.decision_id]: 'GENERATING' },
      };
    }

    case 'patch.verifying': {
      const p = envelope.payload as { decision_id: string };
      return {
        ...state,
        patchStages: { ...state.patchStages, [p.decision_id]: 'VERIFYING' },
      };
    }

    case 'patch.generated':
    case 'patch.updated': {
      const patch = envelope.payload as CodeRepairPatch;
      const nextStages = { ...state.patchStages };
      delete nextStages[patch.decision_id];
      return {
        ...state,
        patchStages: nextStages,
        patchesByDecisionId: { ...state.patchesByDecisionId, [patch.decision_id]: patch },
      };
    }

    case 'autonomy.changed': {
      const p = envelope.payload as { mode: AutonomyMode; confidence_threshold?: number };
      return {
        ...state,
        autonomyMode: p.mode,
        confidenceThreshold: p.confidence_threshold ?? state.confidenceThreshold,
      };
    }

    case 'provider.changed': {
      const p = envelope.payload as { repair_provider: string; local_only_code: boolean };
      return {
        ...state,
        providers: {
          ...state.providers,
          repair_provider: p.repair_provider,
          local_only_code: p.local_only_code,
          available_repair_providers: state.providers.available_repair_providers.map((opt) => ({
            ...opt,
            active: opt.id === p.repair_provider,
          })),
        },
      };
    }

    case 'policy.proposed':
    case 'policy.merged': {
      const prop = envelope.payload as PolicyProposal;
      const without = state.policies.filter((x) => x.policy_id !== prop.policy_id);
      return { ...state, policies: [prop, ...without] };
    }

    case 'metrics.updated': {
      return { ...state, metrics: envelope.payload as MetricsSummary };
    }

    default:
      return state;
  }
}

async function apiJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
  });
  if (!res.ok) {
    const detail = await res.text().catch(() => res.statusText);
    throw new Error(detail || `HTTP ${res.status}`);
  }
  return (await res.json()) as T;
}

export function usePipeGuard() {
  const [state, setState] = useState<ControlTowerState>(initialControlTowerState);
  const reconnectDelayRef = useRef(1000);

  const hydrate = useCallback(async () => {
    const [eventsRes, metricsRes, autonomyRes, providersRes, patchesRes, policiesRes, integrationsRes, shadowRes, auditRes] =
      await Promise.allSettled([
        apiJson<{ items: EventDecisionRecord[] }>('/api/v1/events?limit=100'),
        apiJson<MetricsSummary>('/api/v1/metrics/summary'),
        apiJson<{ mode: AutonomyMode; confidence_threshold: number }>('/api/v1/autonomy'),
        apiJson<ProviderConfig>('/api/v1/providers'),
        apiJson<{ items: CodeRepairPatch[] }>('/api/v1/patches'),
        apiJson<{ items: PolicyProposal[]; policy_version_sha: string }>('/api/v1/policies'),
        apiJson<{ items: IntegrationItem[] }>('/api/v1/integrations'),
        apiJson<ShadowReport>('/api/v1/shadow-report'),
        apiJson<{ items: AuditLogEntry[] }>('/api/v1/audit-logs?limit=100'),
      ]);

    setState((prev) => {
      const records =
        eventsRes.status === 'fulfilled' && Array.isArray(eventsRes.value?.items)
          ? eventsRes.value.items
          : prev.records;
      const patchesMap = { ...prev.patchesByDecisionId };
      if (patchesRes.status === 'fulfilled' && Array.isArray(patchesRes.value?.items)) {
        for (const p of patchesRes.value.items) {
          patchesMap[p.decision_id] = p;
        }
      }
      return {
        ...prev,
        records,
        selectedDecisionId: prev.selectedDecisionId ?? records[0]?.decision.decision_id ?? null,
        patchesByDecisionId: patchesMap,
        metrics:
          metricsRes.status === 'fulfilled' &&
          typeof metricsRes.value?.saved_compute_usd === 'number'
            ? metricsRes.value
            : prev.metrics,
        autonomyMode:
          autonomyRes.status === 'fulfilled' && typeof autonomyRes.value?.mode === 'string'
            ? autonomyRes.value.mode
            : prev.autonomyMode,
        confidenceThreshold:
          autonomyRes.status === 'fulfilled' &&
          typeof autonomyRes.value?.confidence_threshold === 'number'
            ? autonomyRes.value.confidence_threshold
            : prev.confidenceThreshold,
        providers:
          providersRes.status === 'fulfilled' &&
          Array.isArray(providersRes.value?.available_repair_providers)
            ? providersRes.value
            : prev.providers,
        policies:
          policiesRes.status === 'fulfilled' && Array.isArray(policiesRes.value?.items)
            ? policiesRes.value.items
            : prev.policies,
        policyVersionSha:
          policiesRes.status === 'fulfilled' &&
          typeof policiesRes.value?.policy_version_sha === 'string'
            ? policiesRes.value.policy_version_sha
            : prev.policyVersionSha,
        integrations:
          integrationsRes.status === 'fulfilled' && Array.isArray(integrationsRes.value?.items)
            ? integrationsRes.value.items
            : prev.integrations,
        shadowReport:
          shadowRes.status === 'fulfilled' &&
          typeof shadowRes.value?.total_decisions_evaluated === 'number'
            ? shadowRes.value
            : prev.shadowReport,
        auditLogs:
          auditRes.status === 'fulfilled' && Array.isArray(auditRes.value?.items)
            ? auditRes.value.items
            : prev.auditLogs,
      };
    });
  }, []);

  useEffect(() => {
    void hydrate();

    if (typeof WebSocket === 'undefined') return;
    let closed = false;
    let ws: WebSocket | null = null;
    let timer: ReturnType<typeof setTimeout> | null = null;

    const connect = () => {
      if (closed) return;
      const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      ws = new WebSocket(`${proto}//${window.location.host}/ws/stream`);

      ws.onopen = () => {
        reconnectDelayRef.current = 1000;
        setState((prev) => ({ ...prev, wsConnected: true }));
        void hydrate();
      };

      ws.onmessage = (evt) => {
        try {
          const envelope = JSON.parse(evt.data as string) as WSEventEnvelope;
          setState((prev) => reduceStreamEnvelope(prev, envelope));
        } catch {
          // Ignore malformed frames
        }
      };

      ws.onclose = () => {
        if (closed) return;
        setState((prev) => ({ ...prev, wsConnected: false }));
        const delay = reconnectDelayRef.current;
        reconnectDelayRef.current = Math.min(delay * 2, 10000);
        timer = setTimeout(connect, delay);
      };
    };

    connect();
    return () => {
      closed = true;
      if (timer) clearTimeout(timer);
      ws?.close();
    };
  }, [hydrate]);

  const selectDecision = useCallback((decisionId: string | null) => {
    setState((prev) => ({ ...prev, selectedDecisionId: decisionId }));
  }, []);

  const setScrollLocked = useCallback((locked: boolean) => {
    setState((prev) => ({ ...prev, isScrollLocked: locked }));
  }, []);

  const flushBuffer = useCallback(() => {
    setState((prev) => ({
      ...prev,
      records: [...prev.bufferedRecords, ...prev.records].slice(0, 200),
      bufferedRecords: [],
      isScrollLocked: false,
    }));
  }, []);

  const setAutonomy = useCallback(async (mode: AutonomyMode, confidenceThreshold?: number) => {
    const payload = await apiJson<{ mode: AutonomyMode; confidence_threshold: number }>(
      '/api/v1/autonomy',
      {
        method: 'PUT',
        body: JSON.stringify({
          mode,
          ...(confidenceThreshold !== undefined ? { confidence_threshold: confidenceThreshold } : {}),
        }),
      },
    );
    setState((prev) => ({
      ...prev,
      autonomyMode: payload.mode,
      confidenceThreshold: payload.confidence_threshold,
    }));
    void hydrate();
  }, [hydrate]);

  const switchProvider = useCallback(async (repairProvider: string) => {
    const cfg = await apiJson<ProviderConfig>('/api/v1/providers', {
      method: 'PUT',
      body: JSON.stringify({ repair_provider: repairProvider }),
    });
    setState((prev) => ({ ...prev, providers: cfg }));
    void hydrate();
  }, [hydrate]);

  const approveDecision = useCallback(async (decisionId: string) => {
    const dec = await apiJson<DecisionResult>(`/api/v1/decisions/${decisionId}/approve`, {
      method: 'POST',
      body: JSON.stringify({}),
    });
    setState((prev) =>
      reduceStreamEnvelope(prev, {
        type: 'decision.updated',
        sequence: 0,
        timestamp: new Date().toISOString(),
        payload: dec,
      }),
    );
    void hydrate();
  }, [hydrate]);

  const rejectDecision = useCallback(async (decisionId: string, reason?: string) => {
    const dec = await apiJson<DecisionResult>(`/api/v1/decisions/${decisionId}/reject`, {
      method: 'POST',
      body: JSON.stringify(reason ? { reason } : {}),
    });
    setState((prev) =>
      reduceStreamEnvelope(prev, {
        type: 'decision.updated',
        sequence: 0,
        timestamp: new Date().toISOString(),
        payload: dec,
      }),
    );
    void hydrate();
  }, [hydrate]);

  const openPatchPR = useCallback(async (patchId: string) => {
    const patch = await apiJson<CodeRepairPatch>(`/api/v1/patches/${patchId}/open-pr`, {
      method: 'POST',
      body: JSON.stringify({}),
    });
    setState((prev) =>
      reduceStreamEnvelope(prev, {
        type: 'patch.updated',
        sequence: 0,
        timestamp: new Date().toISOString(),
        payload: patch,
      }),
    );
    void hydrate();
  }, [hydrate]);

  const rejectPatch = useCallback(async (patchId: string, reason?: string) => {
    const patch = await apiJson<CodeRepairPatch>(`/api/v1/patches/${patchId}/reject`, {
      method: 'POST',
      body: JSON.stringify(reason ? { reason } : {}),
    });
    setState((prev) =>
      reduceStreamEnvelope(prev, {
        type: 'patch.updated',
        sequence: 0,
        timestamp: new Date().toISOString(),
        payload: patch,
      }),
    );
    void hydrate();
  }, [hydrate]);

  const previewPolicy = useCallback(async (naturalLanguageRule: string) => {
    return apiJson<PolicyPreviewResponse>('/api/v1/policies/preview', {
      method: 'POST',
      body: JSON.stringify({ natural_language_rule: naturalLanguageRule, lookback_events: 50 }),
    });
  }, []);

  const createPolicy = useCallback(async (naturalLanguageRule: string) => {
    const prop = await apiJson<PolicyProposal>('/api/v1/policies', {
      method: 'POST',
      body: JSON.stringify({ natural_language_rule: naturalLanguageRule }),
    });
    setState((prev) =>
      reduceStreamEnvelope(prev, {
        type: 'policy.proposed',
        sequence: 0,
        timestamp: new Date().toISOString(),
        payload: prop,
      }),
    );
    return prop;
  }, []);

  const mergePolicy = useCallback(async (policyId: string) => {
    const merged = await apiJson<PolicyProposal>(`/api/v1/policies/${policyId}/merge`, {
      method: 'POST',
    });
    setState((prev) =>
      reduceStreamEnvelope(prev, {
        type: 'policy.merged',
        sequence: 0,
        timestamp: new Date().toISOString(),
        payload: merged,
      }),
    );
    void hydrate();
    return merged;
  }, [hydrate]);

  const simulateCalibration = useCallback(async (confidenceThreshold: number) => {
    return apiJson<CalibrationSimulation>('/api/v1/calibration/simulate', {
      method: 'POST',
      body: JSON.stringify({ confidence_threshold: confidenceThreshold }),
    });
  }, []);

  const fetchLineage = useCallback(async (modelName: string) => {
    return apiJson<LineageGraph>(`/api/v1/lineage/${encodeURIComponent(modelName)}`);
  }, []);

  const fetchGraphOverview = useCallback(async () => {
    return apiJson<RelateGraphOverview>('/api/v1/graph/overview');
  }, []);

  const fetchModelContext = useCallback(async (modelName: string) => {
    return apiJson<RelateModelContext>(`/api/v1/graph/context/${encodeURIComponent(modelName)}`);
  }, []);

  const askGraph = useCallback(async (question: string, presetId?: string) => {
    return apiJson<RelateAskResponse>('/api/v1/graph/ask', {
      method: 'POST',
      body: JSON.stringify({ question, preset_id: presetId ?? null }),
    });
  }, []);

  const syncLocale = useCallback(async (locale: 'en' | 'tr') => {
    try {
      await apiJson<{ locale: string }>('/api/v1/locale', {
        method: 'PUT',
        body: JSON.stringify({ locale }),
      });
    } catch {
      // UI language change stays active even if offline
    }
  }, []);

  return {
    state,
    actions: {
      hydrate,
      selectDecision,
      setScrollLocked,
      flushBuffer,
      setAutonomy,
      switchProvider,
      approveDecision,
      rejectDecision,
      openPatchPR,
      rejectPatch,
      previewPolicy,
      createPolicy,
      mergePolicy,
      simulateCalibration,
      fetchLineage,
      fetchGraphOverview,
      fetchModelContext,
      askGraph,
      syncLocale,
    },
  };
}
