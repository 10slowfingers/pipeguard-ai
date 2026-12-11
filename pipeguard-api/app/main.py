from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime, timezone
import logging
from pathlib import Path
from typing import Any, AsyncIterator

logger = logging.getLogger(__name__)

from fastapi import FastAPI

from app.config import settings
from app.providers.base import DecisionProvider
from app.providers.fallback import DeterministicFallbackRepairProvider, HeuristicDecisionProvider
from app.providers.gemini_decision import GeminiDecisionProvider
from app.providers.repair_providers import (
    OpenAICompatibleRepairProvider,
    RepairProvider,
    RepairProviderRegistry,
)
from app.routers.control_plane import router as control_plane_router
from app.routers.events import router as events_router
from app.services.db_store import PostgresStore
from app.services.dbt_sandbox import DbtSandboxVerifier
from app.services.git_pr_service import GitPRService
from app.services.manifest_lineage import ManifestLineageResolver
from app.services.relate_graph import RelateGraphStore
from app.services.ws_manager import WSManager
from app.services.yaml_policy_engine import YamlPolicyEngine


def _is_configured_key(value: str) -> bool:
    cleaned = value.strip()
    if not cleaned:
        return False
    lower = cleaned.lower()
    return not lower.startswith(("your_", "change_me", "replace_me", "<"))


def _default_repair_registry() -> RepairProviderRegistry:
    cloud_model = settings.repair_model.strip()
    local_model = settings.local_repair_model.strip()
    cloud: RepairProvider
    if _is_configured_key(settings.openrouter_api_key) and cloud_model:
        cloud = OpenAICompatibleRepairProvider(
            provider_id=f"openrouter:{cloud_model}",
            model_name=cloud_model,
            local_only_code=False,
            base_url=settings.openrouter_base_url,
            api_key=settings.openrouter_api_key,
        )
    else:
        fallback_label = cloud_model or "unconfigured"
        cloud = DeterministicFallbackRepairProvider(
            provider_id=f"openrouter:{fallback_label}",
            model_name=f"{fallback_label} (offline-fallback)",
            local_only_code=False,
        )
    local_label = local_model or "unconfigured"
    local = OpenAICompatibleRepairProvider(
        provider_id=f"local:{local_label}",
        model_name=local_label,
        local_only_code=True,
        base_url=settings.local_repair_base_url,
        api_key=settings.local_repair_api_key,
    )
    return RepairProviderRegistry(providers=[cloud, local], active_id=cloud.provider_id)


def _autoload_lineage(dbt_dir: Path) -> ManifestLineageResolver | None:
    if not (dbt_dir / "dbt_project.yml").exists():
        return None
    try:
        return ManifestLineageResolver.from_dbt_project(dbt_project_dir=dbt_dir)
    except Exception:
        return None


def create_app(
    decision_provider: DecisionProvider | None = None,
    repair_registry: RepairProviderRegistry | None = None,
    sandbox_verifier: DbtSandboxVerifier | None = None,
    git_pr_service: GitPRService | None = None,
    lineage_resolver: ManifestLineageResolver | None = None,
    policy_engine: YamlPolicyEngine | None = None,
    policy_yaml_path: Path | None = None,
    database_url: str | None = None,
    relate_store_path: str | None = None,
    ingest_key: str | None = None,
    admin_token: str | None = None,
    autonomy_mode: str | None = None,
    confidence_threshold: float | None = None,
) -> FastAPI:
    db_url = settings.database_url if database_url is None else database_url
    db_store = PostgresStore(db_url)

    graph_path = settings.relate_store_path if relate_store_path is None else relate_store_path
    try:
        relate_store = RelateGraphStore(graph_path)
    except Exception as exc:
        logger.warning("Failed to open Neo4j Relate store at %s (%s); falling back to :memory:", graph_path, exc)
        relate_store = RelateGraphStore(":memory:")

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI) -> AsyncIterator[None]:
        if await db_store.connect():
            await db_store.hydrate_state(app_instance.state)
            for rec in reversed(app_instance.state.event_log):
                relate_store.record_event_decision(rec)
            for patch in app_instance.state.patches_by_id.values():
                relate_store.record_patch(patch)
        try:
            yield
        finally:
            await db_store.close()
            relate_store.close()

    application = FastAPI(title="PipeGuard AI", version="0.1.0", lifespan=lifespan)

    yaml_path = policy_yaml_path or Path(settings.policy_yaml_path)
    dbt_dir = Path(settings.dbt_project_dir)

    application.state.db_store = db_store
    application.state.relate_store = relate_store
    application.state.locale = "en"
    application.state.autonomy_mode = (autonomy_mode or settings.initial_autonomy_mode).upper()
    application.state.autonomy_updated_at = datetime.now(timezone.utc).isoformat()
    application.state.confidence_threshold = (
        confidence_threshold if confidence_threshold is not None else settings.confidence_threshold
    )
    application.state.ingest_key = ingest_key if ingest_key is not None else settings.pipeguard_ingest_key
    application.state.admin_token = admin_token if admin_token is not None else settings.pipeguard_admin_token
    application.state.policy_yaml_path = yaml_path
    application.state.policy_engine = policy_engine or YamlPolicyEngine.from_file(yaml_path)
    application.state.lineage_resolver = lineage_resolver or _autoload_lineage(dbt_dir)
    if application.state.lineage_resolver is not None:
        relate_store.sync_lineage(application.state.lineage_resolver)
    relate_store.sync_policies(application.state.policy_engine._policies)
    decision_model = settings.decision_model.strip()
    application.state.decision_provider = decision_provider or (
        GeminiDecisionProvider(
            api_key=settings.gemini_api_key,
            model=decision_model,
            timeout_sec=settings.decision_timeout_sec,
        )
        if _is_configured_key(settings.gemini_api_key) and decision_model
        else HeuristicDecisionProvider()
    )
    application.state.repair_registry = repair_registry or _default_repair_registry()
    application.state.sandbox_verifier = sandbox_verifier or DbtSandboxVerifier(
        dbt_project_dir=dbt_dir,
        sandbox_root=Path(settings.sandbox_tmp_dir),
        max_concurrent_runs=settings.max_concurrent_sandbox_runs,
    )
    application.state.git_pr_service = git_pr_service or GitPRService()
    application.state.ws_manager = WSManager()
    application.state.decisions_by_key = {}
    application.state.event_log = []
    application.state.patches_by_id = {}
    application.state.policy_proposals = {}
    application.state.audit_logs = []

    application.include_router(events_router)
    application.include_router(control_plane_router)

    @application.get("/health")
    async def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "db": "connected" if application.state.db_store.connected else "in-memory",
            "relate": "connected" if application.state.relate_store.connected else "disabled",
            "autonomy_mode": application.state.autonomy_mode,
            "policy_version_sha": application.state.policy_engine.version_sha,
            "repair_provider": application.state.repair_registry.active.provider_id,
        }

    return application


app = create_app()
