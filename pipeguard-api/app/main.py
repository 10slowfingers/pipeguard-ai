from fastapi import FastAPI

from app.config import settings

app = FastAPI(title="PipeGuard AI", version="0.1.0")


@app.get("/health")
async def health() -> dict[str, str]:
    return {
        "status": "ok",
        "autonomy_mode": settings.initial_autonomy_mode,
        "repair_provider": f"openrouter:{settings.repair_model}",
    }
