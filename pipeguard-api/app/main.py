from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI

from app.config import settings
from app.providers.base import DecisionProvider
from app.providers.gemini_decision import GeminiDecisionProvider
from app.routers.events import router as events_router
from app.services.manifest_lineage import ManifestLineageResolver
from app.services.yaml_policy_engine import YamlPolicyEngine


def create_app(
    decision_provider: DecisionProvider | None = None,
    lineage_resolver: ManifestLineageResolver | None = None,
    policy_engine: YamlPolicyEngine | None = None,
    ingest_key: str | None = None,
    autonomy_mode: str | None = None,
    confidence_threshold: float | None = None,
) -> FastAPI:
    application = FastAPI(title="PipeGuard AI", version="0.1.0")

    application.state.autonomy_mode = (autonomy_mode or settings.initial_autonomy_mode).upper()
    application.state.confidence_threshold = (
        confidence_threshold if confidence_threshold is not None else settings.confidence_threshold
    )
    application.state.ingest_key = ingest_key if ingest_key is not None else settings.pipeguard_ingest_key
    application.state.policy_engine = policy_engine or YamlPolicyEngine.from_file(Path(settings.policy_yaml_path))
    application.state.lineage_resolver = lineage_resolver
    application.state.decision_provider = decision_provider or (
        GeminiDecisionProvider(api_key=settings.gemini_api_key, model=settings.decision_model)
        if settings.gemini_api_key
        else None
    )
    application.state.decisions_by_key = {}
    application.state.event_log = []

    application.include_router(events_router)

    @application.get("/health")
    async def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "autonomy_mode": application.state.autonomy_mode,
            "policy_version_sha": application.state.policy_engine.version_sha,
            "repair_provider": f"openrouter:{settings.repair_model}",
        }

    return application


app = create_app()
