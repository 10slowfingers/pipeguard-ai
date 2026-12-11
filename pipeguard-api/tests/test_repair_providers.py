from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from app.providers.repair_providers import (
    OpenAICompatibleRepairProvider,
    RepairProviderRegistry,
)


class _StubCompletions:
    def __init__(self, payload: dict) -> None:
        self.payload = payload
        self.last_kwargs: dict | None = None

    async def create(self, **kwargs):
        self.last_kwargs = kwargs
        content = json.dumps(self.payload)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
            usage=SimpleNamespace(prompt_tokens=420, completion_tokens=180),
        )


def _stub_client(payload: dict):
    completions = _StubCompletions(payload)
    return SimpleNamespace(chat=SimpleNamespace(completions=completions)), completions


async def test_repair_provider_generates_structured_patch_and_tracks_tokens() -> None:
    expected = {
        "root_cause": "Column gross_amt_usd was renamed to gross_amount_usd in stg_orders.",
        "summary": "Update column reference in fct_revenue.sql",
        "unified_diff": "--- a/models/marts/fct_revenue.sql\n+++ b/models/marts/fct_revenue.sql\n@@ -1 +1 @@\n-gross_amt_usd\n+gross_amount_usd",
        "patched_code": "SELECT SUM(o.gross_amount_usd) AS total_revenue FROM {{ ref('stg_orders') }} o",
    }
    client, completions = _stub_client(expected)
    provider = OpenAICompatibleRepairProvider(
        provider_id="local:muse-glimmer",
        model_name="muse-glimmer",
        local_only_code=True,
        client=client,
    )

    out = await provider.generate_patch({"file_path": "models/marts/fct_revenue.sql"})

    assert completions.last_kwargs is not None
    assert completions.last_kwargs["model"] == "muse-glimmer"
    assert completions.last_kwargs["response_format"] == {"type": "json_object"}
    assert out.repair_provider == "local:muse-glimmer"
    assert out.root_cause == expected["root_cause"]
    assert out.patched_code == expected["patched_code"]
    assert out.input_tokens == 420
    assert out.output_tokens == 180
    assert out.generation_latency_ms >= 0.0


async def test_repair_provider_compiles_natural_language_policy() -> None:
    expected = {
        "id": "no_weekend_scale_up_non_finance",
        "description": "Hafta sonları finans hariç sunucu büyütme",
        "when": {
            "days_of_week": ["SATURDAY", "SUNDAY"],
            "exclude_domains": ["finance"],
            "proposed_action": "SCALE_UP",
        },
        "then": {
            "override_action": "DEFER",
            "reason": "Hafta sonu finans dışı SCALE_UP kuralı",
        },
    }
    client, _ = _stub_client(expected)
    provider = OpenAICompatibleRepairProvider(
        provider_id="openrouter:meta/muse-spark-open",
        model_name="meta/muse-spark-open",
        local_only_code=False,
        client=client,
    )

    compiled = await provider.compile_policy("Hafta sonları finans hariç sunucu büyütme")
    assert compiled["id"] == "no_weekend_scale_up_non_finance"
    assert compiled["then"]["override_action"] == "DEFER"


def test_registry_switches_between_cloud_and_local_glimmer() -> None:
    c1, _ = _stub_client({})
    c2, _ = _stub_client({})
    cloud = OpenAICompatibleRepairProvider(
        provider_id="openrouter:meta/muse-spark-open",
        model_name="meta/muse-spark-open",
        local_only_code=False,
        client=c1,
    )
    local = OpenAICompatibleRepairProvider(
        provider_id="local:muse-glimmer",
        model_name="muse-glimmer",
        local_only_code=True,
        client=c2,
    )
    registry = RepairProviderRegistry(providers=[cloud, local], active_id=cloud.provider_id)

    assert registry.active.provider_id == "openrouter:meta/muse-spark-open"
    assert registry.active.local_only_code is False

    registry.switch("local:muse-glimmer")
    assert registry.active.provider_id == "local:muse-glimmer"
    assert registry.active.local_only_code is True

    with pytest.raises(ValueError, match="Unknown repair provider"):
        registry.switch("unknown:model")


async def test_repair_provider_respects_locale_in_system_prompt() -> None:
    expected = {
        "root_cause": "Missing column.",
        "summary": "Restored column.",
        "unified_diff": "",
        "patched_code": "SELECT 1",
    }
    client, completions = _stub_client(expected)
    provider = OpenAICompatibleRepairProvider(
        provider_id="openrouter:meta/muse-ember",
        model_name="meta/muse-ember",
        local_only_code=False,
        client=client,
    )

    await provider.generate_patch({"file_path": "models/a.sql", "locale": "en"})
    assert completions.last_kwargs is not None
    assert "in English" in completions.last_kwargs["messages"][0]["content"]

    await provider.generate_patch({"file_path": "models/a.sql", "locale": "tr"})
    assert "in Turkish" in completions.last_kwargs["messages"][0]["content"]
