from __future__ import annotations

import pytest

from app.config import settings


@pytest.fixture(autouse=True)
def _isolate_tests_from_host_env_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    """Prevent developer host .env keys or live store paths from leaking into unit tests."""
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(settings, "openrouter_api_key", "")
    monkeypatch.setattr(settings, "relate_store_path", ":memory:")
