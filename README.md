# PipeGuard AI

Self-hosted, scheduler-level **Agentic FinOps & Verified Self-Healing** control plane for **Apache Airflow** and **dbt**.

PipeGuard evaluates every task before compute starts (`pre_execute`, fail-open `< 450 ms`) using a single expected-cost formula and Git-native deterministic YAML policies. When a task fails (`on_failure_callback`), it generates a patch, verifies it inside an isolated `dbt build --select <model>+` + DuckDB row-diff sandbox, and opens a GitHub PR only if tests pass — never auto-merging to production.

## Core Guarantees

1. **Pre-Flight Single Cost Formula:** Minimizes `compute(a) + P(SLA breach | a) * expected_delay_hours * breach_cost_per_hour` across `RUN_NOW`, `DEFER`, `DOWNGRADE`, and `SCALE_UP`.
2. **Metadata-Only Layer 1:** `DecisionProvider` (`gemini-decision-1`, 0 output tokens) never receives SQL or Python source code.
3. **Git-Native Governance:** Priority & SLA metadata live in `dbt` (`meta.pipeguard`); untagged models inherit downstream criticality from `manifest.json`. Deterministic overrides live in `policies/pipeguard_policy.yaml` (SSOT).
4. **Verified PRs Only (No Auto-Merge):** Every repair runs in `/tmp/pipeguard-sandbox/<patch_id>/` against read-only `/workspace/dbt_project:ro`. Failing tests escalate to `ESCALATED_TO_HUMAN` with PR creation blocked.
5. **Pluggable Local Privacy:** Switch `RepairProvider` at runtime between OpenRouter (`meta/muse-spark-open`) and local **Muse Glimmer (Apache 2.0)** so source code never leaves your machine.
6. **Fail-Open Scheduler Safety:** If PipeGuard or PostgreSQL is unreachable, Airflow proceeds immediately with `RUN_NOW`.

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
| `pipeguard-api/` | FastAPI control plane, cost formula, `manifest.json` lineage, YAML policy engine, `dbt-duckdb` sandbox, GitHub PR delivery & PostgreSQL 16 store (`uv`) |
| `pipeguard-ui/` | React + TypeScript + Tailwind Control Tower SPA (`pnpm`) |
| `integrations/` | `pipeguard-airflow` fail-open scheduler hook package (`uv`) |
| `dag-simulator/` | Optional `--profile demo` 6-scene event generator (`uv`) |
| `airflow/dags/` | Live Apache Airflow 2.10 DAGs (`pipeguard_live_demo`, `nyc_taxi_live_pipeline`, `diamonds_pricing_pipeline`) |
| `dbt_project/` | Real `dbt-duckdb` project (`stg_orders`, `fraud_features`, `fct_revenue`, `marketing_weekly`, `nyc_taxis`, `diamonds`) |
| `policies/` | Active `pipeguard_policy.yaml` deterministic rules (SSOT) |
| `db/` | PostgreSQL 16 schema (`init.sql`) |
| `bruno/` | Local API contract test suite (`bru`) |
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

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) and [AGENTS.md](AGENTS.md) for branch workflow, TDD gates, and Conventional Commit standards.
