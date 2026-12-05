-- =============================================================================
-- PipeGuard AI — PostgreSQL 16 Schema (db/init.sql)
-- Matches docs/architecture.md v2.1.0
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- 1. EVENTS: Airflow pre_execute / on_failure or demo profile events
CREATE TABLE events (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    idempotency_key         VARCHAR(160) NOT NULL UNIQUE,
    occurred_at             TIMESTAMPTZ NOT NULL,
    hook_phase              VARCHAR(16) NOT NULL CHECK (hook_phase IN ('pre_execute', 'on_failure')),
    orchestrator            VARCHAR(16) NOT NULL CHECK (orchestrator IN ('airflow', 'dbt', 'spark')),
    dag_id                  VARCHAR(128) NOT NULL,
    task_id                 VARCHAR(128) NOT NULL,
    dbt_model               VARCHAR(128),
    run_id                  VARCHAR(128) NOT NULL,
    try_number              INTEGER NOT NULL DEFAULT 1 CHECK (try_number >= 1),
    event_type              VARCHAR(32) NOT NULL CHECK (
                                event_type IN (
                                    'TASK_QUEUED', 'VOLUME_SPIKE', 'OOM_ERROR',
                                    'SCHEMA_DRIFT', 'SQL_ERROR', 'OVERPROVISIONED_RUN'
                                )
                            ),
    environment             VARCHAR(16) NOT NULL DEFAULT 'production',
    source_mode             VARCHAR(16) NOT NULL DEFAULT 'live' CHECK (source_mode IN ('live', 'demo')),
    domain                  VARCHAR(64) NOT NULL DEFAULT 'core_etl',
    inherited_from          VARCHAR(128),
    current_tier            VARCHAR(16) NOT NULL,
    estimated_run_cost_usd  NUMERIC(10, 4) NOT NULL CHECK (estimated_run_cost_usd >= 0),
    payload_json            JSONB NOT NULL,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_events_occurred_at ON events (occurred_at DESC);
CREATE INDEX idx_events_dag_task ON events (dag_id, task_id);

-- 2. DECISIONS (decision_log): Cost formula breakdown, policy SHA and directives
CREATE TABLE decisions (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_id                UUID NOT NULL UNIQUE REFERENCES events(id) ON DELETE CASCADE,
    decision_provider       VARCHAR(64) NOT NULL DEFAULT 'gemini-decision-1',
    action                  VARCHAR(16) NOT NULL CHECK (
                                action IN ('RUN_NOW', 'DEFER', 'DOWNGRADE', 'SCALE_UP', 'REPAIR_CODE', 'ASK_HUMAN')
                            ),
    sla_risk_score          REAL NOT NULL CHECK (sla_risk_score >= 0.0 AND sla_risk_score <= 10.0),
    confidence              REAL NOT NULL CHECK (confidence >= 0.0 AND confidence <= 1.0),
    latency_ms              REAL NOT NULL CHECK (latency_ms >= 0.0),
    output_tokens           INTEGER NOT NULL DEFAULT 0 CHECK (output_tokens >= 0),
    autonomy_mode           VARCHAR(16) NOT NULL CHECK (autonomy_mode IN ('SHADOW', 'COPILOT', 'AUTOPILOT')),
    execution_status        VARCHAR(24) NOT NULL CHECK (
                                execution_status IN (
                                    'AUTO_APPLIED', 'PENDING_APPROVAL', 'APPROVED', 'REJECTED', 'SIMULATED'
                                )
                            ),
    policy_version_sha      VARCHAR(72) NOT NULL,
    cost_breakdown          JSONB NOT NULL DEFAULT '[]'::jsonb,
    policy_override         JSONB,
    directives              JSONB NOT NULL,
    rationale_factors       JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resolved_at             TIMESTAMPTZ
);

CREATE INDEX idx_decisions_created_at ON decisions (created_at DESC);
CREATE INDEX idx_decisions_status ON decisions (execution_status);

-- 3. CODE_PATCHES: RepairProvider diffs, dbt build + row diff proof & PR record (no auto-merge)
CREATE TABLE code_patches (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    decision_id             UUID NOT NULL UNIQUE REFERENCES decisions(id) ON DELETE CASCADE,
    event_id                UUID NOT NULL REFERENCES events(id) ON DELETE CASCADE,
    repair_provider         VARCHAR(64) NOT NULL DEFAULT 'openrouter:meta/muse-spark-open',
    file_path               VARCHAR(256) NOT NULL,
    language                VARCHAR(16) NOT NULL CHECK (language IN ('sql', 'python')),
    root_cause              TEXT NOT NULL,
    summary                 TEXT NOT NULL,
    unified_diff            TEXT NOT NULL,
    patched_code            TEXT NOT NULL,
    safety_checks           JSONB NOT NULL,
    sandbox_verification    JSONB NOT NULL,
    pr_branch               VARCHAR(128),
    pr_url                  VARCHAR(256),
    status                  VARCHAR(24) NOT NULL CHECK (
                                status IN (
                                    'GENERATING', 'VERIFYING', 'PR_READY', 'PR_OPENED',
                                    'ESCALATED_TO_HUMAN', 'REJECTED', 'SIMULATED', 'FAILED'
                                )
                            ),
    generation_latency_ms   REAL NOT NULL CHECK (generation_latency_ms >= 0.0),
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_code_patches_status ON code_patches (status);
CREATE INDEX idx_code_patches_created_at ON code_patches (created_at DESC);

-- 4. SLA_POLICIES: PR lifecycle for pipeguard_policy.yaml proposals (YAML file is SSOT)
CREATE TABLE sla_policies (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    natural_language_rule   TEXT NOT NULL,
    yaml_content            TEXT NOT NULL,
    yaml_diff               TEXT,
    compiled_rule           JSONB NOT NULL,
    git_status              VARCHAR(24) NOT NULL DEFAULT 'PENDING_MERGE' CHECK (
                                git_status IN ('PENDING_MERGE', 'MERGED', 'REJECTED')
                            ),
    is_active               BOOLEAN NOT NULL DEFAULT FALSE,
    priority                INTEGER NOT NULL DEFAULT 100,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 5. COST_METRICS: Simulated/realized compute savings & per-event AI cost
CREATE TABLE cost_metrics (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    decision_id             UUID NOT NULL UNIQUE REFERENCES decisions(id) ON DELETE CASCADE,
    action                  VARCHAR(16) NOT NULL,
    autonomy_mode           VARCHAR(16) NOT NULL,
    is_simulated            BOOLEAN NOT NULL DEFAULT FALSE,
    baseline_cost_usd       NUMERIC(10, 4) NOT NULL,
    optimized_cost_usd      NUMERIC(10, 4) NOT NULL,
    saved_usd               NUMERIC(10, 4) NOT NULL,
    ai_inference_cost_usd   NUMERIC(10, 6) NOT NULL DEFAULT 0.000000,
    input_tokens            INTEGER NOT NULL DEFAULT 0,
    output_tokens           INTEGER NOT NULL DEFAULT 0,
    sla_breach_prevented    BOOLEAN NOT NULL DEFAULT FALSE,
    verified_pr_created     BOOLEAN NOT NULL DEFAULT FALSE,
    recorded_at             TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_cost_metrics_recorded_at ON cost_metrics (recorded_at DESC);

-- 6. LINEAGE_EDGES: manifest.json lineage & breach_cost inheritance graph
CREATE TABLE lineage_edges (
    id                      SERIAL PRIMARY KEY,
    dag_id                  VARCHAR(128) NOT NULL,
    source_node             VARCHAR(128) NOT NULL,
    target_node             VARCHAR(128) NOT NULL,
    node_type               VARCHAR(32) NOT NULL CHECK (node_type IN ('source', 'staging', 'mart', 'dashboard', 'export')),
    criticality             VARCHAR(16) NOT NULL CHECK (criticality IN ('deferrable', 'low', 'medium', 'high', 'critical')),
    breach_cost_per_hour    NUMERIC(10, 2) NOT NULL DEFAULT 0.00
);

CREATE INDEX idx_lineage_dag_id ON lineage_edges (dag_id);

-- 7. INTEGRATIONS: Connected Airflow, dbt, Spark & GitHub sources
CREATE TABLE integrations (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    provider                VARCHAR(32) NOT NULL CHECK (provider IN ('airflow', 'dbt', 'spark', 'github')),
    name                    VARCHAR(128) NOT NULL,
    status                  VARCHAR(24) NOT NULL DEFAULT 'CONNECTED' CHECK (status IN ('CONNECTED', 'DEGRADED', 'DISCONNECTED')),
    config_json             JSONB NOT NULL DEFAULT '{}'::jsonb,
    last_event_at           TIMESTAMPTZ,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 8. AUDIT_LOGS: Immutable governance ledger
CREATE TABLE audit_logs (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor                   VARCHAR(128) NOT NULL DEFAULT 'operator',
    action_type             VARCHAR(48) NOT NULL,
    entity_type             VARCHAR(32) NOT NULL,
    entity_id               VARCHAR(64) NOT NULL,
    before_state            JSONB,
    after_state             JSONB,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_audit_logs_created_at ON audit_logs (created_at DESC);

-- 9. SYSTEM_STATE: Persisted autonomy mode, threshold & active model providers
CREATE TABLE system_state (
    key                     VARCHAR(64) PRIMARY KEY,
    value                   JSONB NOT NULL,
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO system_state (key, value) VALUES
    ('autonomy_mode', '{"mode": "COPILOT", "confidence_threshold": 0.85}'::jsonb),
    ('providers', '{"decision_provider": "gemini-decision-1", "repair_provider": "openrouter:meta/muse-spark-open"}'::jsonb)
ON CONFLICT (key) DO NOTHING;
