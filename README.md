# PipeGuard AI

Self-hosted, scheduler-level **Agentic FinOps & Verified Self-Healing** control plane for **Apache Airflow** and **dbt** — powered by an embedded **Neo4j Relate** (`relate-db`) connected-context graph.

PipeGuard evaluates every task before compute starts (`pre_execute`, fail-open `< 450 ms`) using a single expected-cost formula, sub-millisecond multi-hop Cypher blast-radius analysis in **Neo4j Relate**, and Git-native deterministic YAML policies. When a task fails (`on_failure_callback`), it queries **Relate episodic graph memory** (prior operator rejections, verified repairs, and downstream dependents) before generating a patch, verifies the patch inside an isolated `dbt build --select <model>+` + DuckDB row-diff sandbox, and opens a GitHub PR only if tests pass — never auto-merging to production.

## Connected Context with Neo4j Relate (`relate-db`)

Stateless AI repair agents repeat the exact same mistakes after an operator rejects a broken fix. PipeGuard v3.0 embeds **Neo4j Relate** (`relate-db`, Rust Cypher engine) directly in-process inside `pipeguard-api` with a persistent, inspectable local store at `./relate_store/`:

```cypher
(:Model)-[:FEEDS]->(:Model)
(:Policy)-[:GOVERNS]->(:Model)
(:Incident)-[:ON_MODEL]->(:Model)
(:Decision)-[:FOR_INCIDENT]->(:Incident)
(:Patch)-[:FIXES]->(:Incident)
(:Patch)-[:MODIFIES]->(:Model)
(:Feedback {verdict, reason})-[:REVIEWED]->(:Patch)
```

- **Sub-Millisecond Multi-Hop Blast Radius (`pre_execute`):** Traverses `(:Model)-[:FEEDS*1..6]->(:Model)` in `~0.6 ms` to compute total downstream `$/hr` SLA risk, active governing policies, and recent failure/rejection counts before compute starts.
- **Closed-Loop Episodic Repair Memory (`on_failure`):** When an operator rejects a patch with a constraint (e.g., *"Do not drop `avg_margin_pct`, the CFO dashboard depends on it"*), PipeGuard writes a `(:Feedback {verdict: "REJECTED", reason})-[:REVIEWED]->(:Patch)-[:MODIFIES]->(:Model)` subgraph into Relate. On the next failure of that model or its neighbors, a single Cypher query retrieves those constraints and injects them into `RepairProvider` — and surfaces the exact recalled lesson inside the UI (**Relate hafızasından bağlandı**).
- **Interactive Connected Context Graph UI & Cypher Explorer:** Inspect model layers, blast radius, operator memory, and run read-only Cypher or preset graph questions via the **Bağlı graf** tab (`GET /api/v1/graph/overview`, `GET /api/v1/graph/context/{model}`, `POST /api/v1/graph/ask`).

### 90-Second Episodic Memory Walkthrough

1. Start the stack (`docker compose --profile airflow up --build`) and open the Control Tower UI at `http://localhost:3000`.
2. Trigger a schema-drift failure on a dbt model (e.g. `diamonds_pricing_pipeline` in Airflow at `http://localhost:8080`, or `POST /api/v1/events`).
3. Inspect the verified patch in the right panel, click **Reddet**, enter a domain constraint (*"avg_margin_pct kolonunu silme, CFO dashboard bekliyor"*), and click **Kaydet ve reddet** — writing `(:Feedback)-[:REVIEWED]->(:Patch)` to `./relate_store/`.
4. Open the **Bağlı graf** tab to see the persisted node/relationship counts, multi-hop blast radius, and run the **Reddedilen onarım dersleri** Cypher query (`< 1 ms`).
5. Trigger the failure a second time: PipeGuard recalls the exact constraint from Relate (`Relate hafızasından bağlandı`), injects it into the repair model, and produces a schema-safe patch that preserves the column and passes `dbt build`.

> **Relate by Neo4j Hackathon Disclosure:** PipeGuard AI v3.0 builds on top of our existing open-source PipeGuard AI control plane (Airflow hooks, cost formula, YAML policy engine, `dbt-duckdb` sandbox, Control Tower UI). All **Neo4j Relate** embedded graph storage (`RelateGraphStore`), Cypher blast-radius queries, closed-loop episodic operator-feedback memory, `/api/v1/graph/*` endpoints, and the **Bağlı graf** / memory-recall UI were designed and implemented specifically for the Relate by Neo4j Hackathon.

## Core Guarantees

1. **Pre-Flight Single Cost Formula:** Minimizes `compute(a) + P(SLA breach | a) * expected_delay_hours * breach_cost_per_hour` across `RUN_NOW`, `DEFER`, `DOWNGRADE`, and `SCALE_UP`.
2. **Embedded Neo4j Relate Context:** In-process Cypher graph (`./relate_store/`) unifying dbt lineage, YAML governance rules, incidents, verified patches, and operator feedback with sub-millisecond reads.
3. **Metadata-Only Layer 1:** `DecisionProvider` (`gemini-decision-1`, 0 output tokens) never receives SQL or Python source code.
4. **Git-Native Governance:** Priority & SLA metadata live in `dbt` (`meta.pipeguard`); untagged models inherit downstream criticality from `manifest.json`. Deterministic overrides live in `policies/pipeguard_policy.yaml` (SSOT).
5. **Verified PRs Only (No Auto-Merge):** Every repair runs in `/tmp/pipeguard-sandbox/<patch_id>/` against read-only `/workspace/dbt_project:ro`. Failing tests escalate to `ESCALATED_TO_HUMAN` with PR creation blocked.
6. **Pluggable Local Privacy:** Switch `RepairProvider` at runtime between OpenRouter (`meta/muse-ember` / `meta/muse-spark-open`) and local **Muse Glimmer (Apache 2.0)** so source code never leaves your machine.
7. **Fail-Open Scheduler Safety:** If PipeGuard or PostgreSQL is unreachable, Airflow proceeds immediately with `RUN_NOW`.

## Model Usage

PipeGuard AI uses a strict **two-layer pluggable AI architecture** that separates lightweight probability estimation from code repair and policy compilation — ensuring source code is never leaked to Layer 1 and can remain 100% local via Meta's Apache 2.0 **Muse Glimmer**.

| Layer | Model / Provider | Role | Data Sent | Privacy & Output Guarantees |
| :--- | :--- | :--- | :--- | :--- |
| **Layer 2 — Core Code Repair & Policy Compiler (Local Privacy)** | **Meta Muse Glimmer (30B, Apache 2.0)** (`local:muse-glimmer` via OpenAI-compatible local endpoint — Ollama / vLLM / LM Studio) | Generates dbt SQL / Python patches on `on_failure` and compiles plain-language FinOps rules into `pipeguard_policy.yaml` PRs. | `traceback`, failing model SQL/Python, `schema_diff` (or NL rule text) | **100% local execution** — source code never leaves the host VPC. Hot-swappable at runtime via `PUT /api/v1/providers` or the **Integrations & Models** UI. |
| **Layer 2 — Core Code Repair & Policy Compiler (Cloud)** | **Meta Muse Ember / Muse Spark Open** (`openrouter:meta/muse-ember` / `openrouter:meta/muse-spark-open` via OpenRouter) | Same Layer 2 repair & YAML policy compilation over OpenRouter for teams without local GPU hardware. | `traceback`, failing model SQL/Python, `schema_diff` (or NL rule text) | Structured JSON output (`root_cause`, `summary`, `unified_diff`, `patched_code`). Every patch is verified in an isolated `dbt build --select <model>+` sandbox before PR eligibility. |
| **Layer 1 — Pre-Flight Risk Scorer** | **Google `gemini-decision-1`** (Decisions API via `google-genai` v1beta) | Estimates calibrated SLA breach probabilities (`NoulAnswer.noul`) for `RUN_NOW`, `DEFER`, `DOWNGRADE`, `SCALE_UP`, plus `sla_risk_score` and `is_code_error`. | **Metadata ONLY** (row counts, tier, duration, SLA, lineage). `source_code` and `traceback` are stripped by `sanitize_metadata_for_decision()`. | **`0` output tokens** (single forward pass, no text generation). Fails open to `RUN_NOW` on timeout/error. |
| **Offline Demo Fallback** | `HeuristicDecisionProvider` & `DeterministicFallbackRepairProvider` | Activates automatically only when API keys are empty, allowing offline evaluation of the full pipeline and real `dbt build` sandbox. | Same strict metadata / schema-diff boundaries | Transparently labeled as `heuristic-fallback` / `(offline-fallback)` in API and UI. |

**Deterministic Authority Rule:** AI models only estimate probabilities and propose patches/rules. Final execution decisions are always governed by deterministic code: the single expected-cost equation (`cost_formula.py`), Git-native `policies/pipeguard_policy.yaml` (SSOT), the mandatory `0.85` confidence wall (`policy_gate.py`), and real `dbt build` + DuckDB row-diff verification (`dbt_sandbox.py`). PipeGuard never auto-merges into production.

## Quickstart (Linux & Windows 11)

```bash
cp .env.example .env
# Edit .env to set PIPEGUARD_INGEST_KEY, PIPEGUARD_ADMIN_TOKEN,
# and optionally GEMINI_API_KEY / OPENROUTER_API_KEY / LOCAL_REPAIR_BASE_URL.

# Production control plane (PostgreSQL 16 + API + Control Tower UI)
docker compose up --build

# Or with the optional 6-scene demo traffic generator
docker compose --profile demo up --build
```

- **Control Tower UI:** `http://localhost:3000`
- **API & Health:** `http://localhost:8000/health`

## Airflow Integration

Install `integrations/` (`pipeguard-airflow`) in your Airflow environment and attach both hooks to `default_args`:

```python
from pipeguard_airflow import make_on_failure_callback, make_pre_execute_hook

default_args = {
    "pre_execute": make_pre_execute_hook(),        # Fail-open < 450 ms, metadata only
    "on_failure_callback": make_on_failure_callback(),
}
```

Set `PIPEGUARD_API_URL` and `PIPEGUARD_INGEST_KEY` in Airflow worker environment variables.

## Repository Layout

| Path | Description |
| :--- | :--- |
| `pipeguard-api/` | FastAPI control plane, embedded **Neo4j Relate** (`relate_graph.py`), cost formula, `manifest.json` lineage, YAML policy engine, `dbt-duckdb` sandbox, GitHub PR delivery & PostgreSQL 16 store (`uv`) |
| `pipeguard-ui/` | React + TypeScript + Tailwind Control Tower SPA with **Bağlı graf** Cypher explorer & memory-recall inspector (`pnpm`) |
| `relate_store/` | Persistent, inspectable embedded **Neo4j Relate** WAL store mounted into `pipeguard-api` |
| `integrations/` | `pipeguard-airflow` fail-open scheduler hook package (`uv`) |
| `dag-simulator/` | Optional `--profile demo` 6-scene event generator (`uv`) |
| `airflow/dags/` | Live Apache Airflow 2.10 DAGs across `.csv`, `.parquet`, `.json`, and `.tsv` datasets |
| `dbt_project/` | Real `dbt-duckdb` project (`stg_orders`, `fraud_features`, `fct_revenue`, `marketing_weekly`, `nyc_taxis`, `diamonds`, `telco_churn`, `health_claims`, `hr_employees`, `box_office`, `pos_orders`) |
| `policies/` | Active `pipeguard_policy.yaml` deterministic rules (SSOT) |
| `db/` | PostgreSQL 16 schema (`init.sql`) |
| `bruno/` | Local API contract test suite including Relate graph verification (`bru`) |
| `docs/` | Technical brief (`docs/tech-brief.md`), architecture (`docs/architecture.md`), and UI design spec (`docs/design.md`) |

## Verification & Tests

```bash
# Backend unit, sandbox & 6-scene E2E tests
uv run --directory pipeguard-api pytest -v

# Live PostgreSQL 16 persistence & restart hydration test (requires Docker db)
docker compose --env-file .env.example up -d db --wait
PIPEGUARD_TEST_DATABASE_URL=postgresql+asyncpg://pipeguard:pipeguard_secret@127.0.0.1:5432/pipeguard \
  uv run --directory pipeguard-api pytest tests/test_postgres_store.py -v

# Airflow hook & Demo simulator tests
uv run --directory integrations pytest -v
uv run --directory dag-simulator pytest -v

# Frontend tests, typecheck & production bundle
pnpm --dir pipeguard-ui test
pnpm --dir pipeguard-ui exec tsc --noEmit
pnpm --dir pipeguard-ui build

# Bruno API contract tests (with API running on :8000)
cd bruno && bru run --env local

# Docker Compose validation
docker compose --env-file .env.example config --quiet
docker compose --profile demo --env-file .env.example config --quiet
```

## Contributing & License

Licensed under the [Apache License 2.0](LICENSE).

See [CONTRIBUTING.md](CONTRIBUTING.md) and [AGENTS.md](AGENTS.md) for branch workflow, TDD gates, and Conventional Commit standards.
