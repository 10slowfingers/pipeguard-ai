# PipeGuard AI — Technical Brief

**Version:** 1.0.0  
**Category:** Scheduler-Level Agentic FinOps & Verified Self-Healing Control Plane  
**Target Ecosystem:** Apache Airflow · dbt (`dbt-duckdb`) · PostgreSQL 16 · Self-Hosted Docker Compose (Linux & Windows 11)

---

## 1. Problem & Positioning

Conventional data observability and FinOps tools operate **after the fact** at the warehouse layer: they report wasted spend or broken models only after compute has already been billed or SLAs have already been breached.

**PipeGuard AI** operates at the **scheduler boundary** as a zero-sensor, fail-open control plane with two hooks:

1. **`pre_execute` (Before Compute Starts):** Evaluates task metadata in a single forward pass (`0` output tokens, zero source-code exposure) and optimizes compute spend against SLA breach risk using one unified cost equation plus deterministic Git-native YAML policies.
2. **`on_failure_callback` (On Task Failure):** Diagnoses code/schema failures, generates a minimal patch, executes real **`dbt build --select <model>+`** and row-count diff verification inside an isolated sandbox, and unlocks a GitHub Pull Request **only if verification passes** — never auto-merging to production.

---

## 2. System Architecture & Two-Layer AI Split

PipeGuard strictly separates **probabilistic estimation (AI)** from **execution authority (deterministic math, YAML policies, and real `dbt build` tests)**.

```mermaid
flowchart LR
    AF["Apache Airflow 2.10\npre_execute + on_failure"] -->|"POST /api/v1/webhooks/airflow\nX-PipeGuard-Key"| API["pipeguard-api\nFastAPI + Python 3.12"]
    DBT["dbt Repo (:ro)\nmeta.pipeguard + manifest.json\n+ pipeguard_policy.yaml"] -.->|"Lineage & SSOT Rules"| API
    API -->|"Layer 1: Metadata ONLY\n0 output tokens"| L1["DecisionProvider\ngemini-decision-1"]
    API -->|"Layer 2: on_failure / YAML PR\nCloud or Local Apache 2.0"| L2["RepairProvider\nmeta/muse-ember / Muse Glimmer"]
    API -->|"Isolated /tmp copy\nSemaphore(2)"| SBX["dbt-duckdb Sandbox\ndbt build + Row Diff"]
    API <-->|"SQLAlchemy 2.0 + asyncpg"| PG[("PostgreSQL 16")]
    API <-->|"REST + WebSocket /ws/stream"| UI["pipeguard-ui\nNginx Proxy + React/TS"]
    SBX -->|"PASS -> PR_READY\nFAIL -> ESCALATED_TO_HUMAN"| GH["GitHub PR / .patch\n(No Auto-Merge)"]
```

### AI vs. Deterministic Responsibility Matrix

| Stage | Engine | Input | Output / Guarantee |
| :--- | :--- | :--- | :--- |
| **Lineage & Priority** | Deterministic (`manifest_lineage.py`) | `dbt` `manifest.json` | Reads `meta.pipeguard`; untagged upstream models inherit highest downstream `tier` & `breach_cost_per_hour`. |
| **Risk Estimation** | **AI Layer 1 (`gemini-decision-1`)** | **Metadata only** (row counts, tier, duration, SLA — *never SQL/Python code*) | Calibrated `NoulAnswer.noul` breach probabilities for `RUN_NOW`, `DEFER`, `DOWNGRADE`, `SCALE_UP`, `sla_risk_score`, and `confidence` (`0` output tokens). |
| **Action Selection** | Deterministic (`cost_formula.py`) | Layer 1 probabilities + tier pricing | Minimizes `compute(a) + P(breach \| a) × expected_delay_hours × breach_cost_per_hour`. Conservative confidence = `min(winner, baseline)`. |
| **Policy & Autonomy Gate** | Deterministic (`yaml_policy_engine.py`, `policy_gate.py`) | `policies/pipeguard_policy.yaml` (SSOT) + `SHADOW/COPILOT/AUTOPILOT` | Overrides model proposals deterministically (e.g., weekend non-finance `SCALE_UP` ban), enforces hard SLA deadline guard, and escalates `< 0.85` confidence to `ASK_HUMAN`. |
| **Patch & Rule Synthesis** | **AI Layer 2 (`openrouter:meta/muse-ember` or local `Muse Glimmer`)** | `traceback`, broken SQL/Python, `schema_diff` (only on `on_failure`) | `root_cause`, `summary`, `unified_diff`, `patched_code` (or NL-to-YAML policy PR proposal). |
| **Verification & Delivery** | Deterministic (`dbt_sandbox.py`, `git_pr_service.py`) | Candidate patch | Runs real `dbt build --select <model>+` + DuckDB row diff in `/tmp/pipeguard-sandbox/<patch_id>/`. Failing patches escalate to `ESCALATED_TO_HUMAN` with PR creation blocked (`HTTP 409`). |

---

## 3. Core Safety, Privacy & Governance Invariants

1. **Zero Source Code in Layer 1:** `sanitize_metadata_for_decision()` recursively strips `error_context`, `source_code`, and `traceback` before any call to `DecisionProvider`.
2. **Local-Only Code Option:** Operators can hot-switch `RepairProvider` at runtime (`PUT /api/v1/providers`) from OpenRouter cloud (`meta/muse-ember`) to local **Muse Glimmer (Apache 2.0)** so source code never leaves the host VPC.
3. **Never Auto-Merge:** Even in `AUTOPILOT` mode, PipeGuard only opens verified Pull Requests (`PR_OPENED`) or provides downloadable `.patch` diffs. Production merges always require human review.
4. **Fail-Open Scheduler Safety:** If PipeGuard API, LLM providers, or PostgreSQL are unreachable or exceed the client timeout budget, Airflow proceeds immediately with `RUN_NOW` (`applied: false`). PipeGuard is never a single point of failure.
5. **Single Source of Truth (SSOT) & Auditability:** Active deterministic rules are read strictly from `policies/pipeguard_policy.yaml`, and its SHA-256 digest (`policy_version_sha`) is stamped on every decision record. Every autonomy change, provider switch, approval, rejection, and policy merge is written to immutable `audit_logs` in PostgreSQL 16.
6. **Two-Scope Authentication:** Ingestion (`/api/v1/events`, `/api/v1/webhooks/*`) uses `X-PipeGuard-Key` (`PIPEGUARD_INGEST_KEY`) with zero admin privileges. Control plane endpoints and `/ws/stream` require `Authorization: Bearer <PIPEGUARD_ADMIN_TOKEN>`, injected server-side by the `pipeguard-ui` Nginx reverse proxy so no secret is ever bundled into browser JavaScript.

---

## 4. Measured Verification & Live Run Results

### Automated Quality Gates
| Suite | Command | Result |
| :--- | :--- | :--- |
| Backend unit, sandbox & 6-scene E2E | `uv run --directory pipeguard-api pytest -v` | **50+ passed** (real `dbt build` sandbox included) |
| Live PostgreSQL 16 persistence & restart hydration | `PIPEGUARD_TEST_DATABASE_URL=... pytest tests/test_postgres_store.py` | **4/4 passed** (events, patches, policies, audit logs survive restart) |
| Airflow hook package | `uv run --directory integrations pytest -v` | **3/3 passed** (metadata-only + fail-open timeout/503) |
| Demo event simulator | `uv run --directory dag-simulator pytest -v` | **3/3 passed** |
| Bruno API contract suite | `cd bruno && bru run --env local` | **6/6 requests, 12/12 assertions passed** (`168 ms`) |
| Control Tower UI (`unslop` design system) | `pnpm --dir pipeguard-ui test && tsc --noEmit && build` | **14/14 vitest passed**, `0` TS errors, `0` anti-slop pattern matches |

### Live End-to-End Runs (Apache Airflow 2.10.5 + Real `gemini-decision-1` + Real `openrouter:meta/muse-ember`)
Verified live across three independent datasets inside Docker Compose:

1. **Core Finance & Risk (`pipeguard_live_demo`):**
   - `dbt_run_marketing_weekly` → `gemini-decision-1` (`407 ms`, conf `0.97`) → `DEFER` (`AUTO_APPLIED`).
   - `dbt_run_fct_revenue_schema_drift` (`on_failure`) → `meta/muse-ember` (`3.24 s`) renamed `gross_amt_usd` → `gross_amount_usd` → `dbt build --select fct_revenue+` **PASSED** (`0.0%` row diff, `PR_READY`).
2. **Independent Public NYC Taxis (`nyc_taxi_live_pipeline` — 6,433 real rows, `seaborn-data/taxis.csv`):**
   - Untagged `stg_nyc_taxis` inherited `critical` / `$3,200/hr` from `fct_taxi_revenue` via `manifest.json`; `gemini-decision-1` returned `conf=0.82 < 0.85` → safety gate escalated to `ASK_HUMAN`.
   - `fct_taxi_revenue` (`fare_usd` drift) → `meta/muse-ember` repaired to `SUM(fare) AS total_fare_usd` → real `dbt build` on 6,433 rows **PASSED** (`8` borough×color groups, `0.0%` row diff, `PR_READY`).
3. **Independent Public Diamonds (`diamonds_pricing_pipeline` — 53,940 real rows, `seaborn-data/diamonds.csv`):**
   - Overprovisioned `xl-32vcpu` `fct_diamond_valuation` → `gemini-decision-1` (`conf=0.99`) → `DEFER` (`AUTO_APPLIED`, **`$19.20` saved** on a single run).
   - `on_failure` on nonexistent `wholesale_margin_pct` → `meta/muse-ember` removed the broken column expression → real `dbt build` on 53,940 rows **PASSED** (`40` cut×clarity groups, `0.0%` diff) and surfaced the diff in `PR_READY` for human review before any merge.

---

## 5. Deployment Topology

Portable across Linux and Windows 11 via Docker Compose:

```bash
# Core self-hosted control plane (PostgreSQL 16 + API + Nginx/React UI)
docker compose up -d --build

# Core + live Apache Airflow 2.10.5 UI (http://127.0.0.1:8080, admin/admin)
docker compose --profile airflow up -d

# Core + optional 6-scene continuous demo simulator
docker compose --profile demo up -d
```

For full API contracts, DDL schema, and UI design tokens, see [architecture.md](architecture.md) and [design.md](design.md).

---

## 6. Planned v3.0 Evolution — Neo4j Relate Connected Context (`relate.devpost.com`)

To evolve PipeGuard AI into a **graph-native, memory-aware data reliability agent** powered by **Neo4j Relate (`relate-db`)**, v3.0 adds an embedded, in-process Rust Cypher graph store (`./relate_store/`):

* **Sub-millisecond In-Process Blast Radius (`pre_execute`):** Multi-hop Cypher lineage (`[:FEEDS*1..6]`) runs in `~0.6 ms` inside FastAPI with zero network hop — preserving the `< 450 ms` scheduler budget while exposing cumulative downstream SLA risk.
* **Episodic Self-Healing Graph Memory (`on_failure`):** Operator approvals and rejections (with free-text reasons) are written as `(:Feedback)-[:REVIEWED]->(:Patch)-[:MODIFIES]->(:Model)` edges. Subsequent repair calls query Relate first so the AI learns from past human rejections (e.g., never dropping a column required by downstream dashboards) instead of repeating mistakes.
* **Interactive Graph Explorer (`RelateGraphView`):** Adds a quiet 4th tab (`Bağlı Graf`) to inspect live Relate nodes/edges, run Cypher/NL impact queries, and audit connected memory provenance.
