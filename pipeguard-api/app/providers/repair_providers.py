from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any, Protocol

from openai import AsyncOpenAI

def _repair_system_prompt(locale: str) -> str:
    lang_name = "Turkish" if locale == "tr" else "English"
    return (
        "You are PipeGuard AI's code repair engine for dbt SQL and Airflow Python pipelines. "
        "Analyze the error traceback, schema_diff, source_code, and optional graph_memory from Neo4j Relate. "
        "If graph_memory.operator_feedback contains past REJECTED patches with operator reasons, you MUST strictly "
        "obey those human constraints and never repeat a rejected approach (e.g. do not drop a column an operator forbade). "
        "Return a strict JSON object with keys: "
        "root_cause (string), summary (string), unified_diff (standard unified diff string), "
        "patched_code (full fixed file content string). "
        f"Write root_cause and summary concisely in {lang_name} for the engineer reviewing the PR. "
        "In summary, explain in 1-2 concrete sentences WHAT you changed in the SQL/Python code, WHY you chose "
        "this fix, whether you applied any Relate graph_memory operator feedback, and if any output column changed. "
        "Never emit DROP TABLE, TRUNCATE, or destructive DDL."
    )


REPAIR_SYSTEM_PROMPT = _repair_system_prompt("en")

POLICY_SYSTEM_PROMPT = (
    "You compile plain-language FinOps/SLA rules into PipeGuard YAML policy JSON objects. "
    "Return a strict JSON object with keys: id (snake_case string), description (string), "
    "when (object supporting optional days_of_week, domains, exclude_domains, proposed_action), "
    "then (object with override_action in RUN_NOW|DEFER|DOWNGRADE|SCALE_UP|ASK_HUMAN and reason string)."
)


@dataclass(frozen=True)
class RawPatchOutput:
    repair_provider: str
    root_cause: str
    summary: str
    unified_diff: str
    patched_code: str
    generation_latency_ms: float
    input_tokens: int = 0
    output_tokens: int = 0


class RepairProvider(Protocol):
    provider_id: str
    model_name: str
    local_only_code: bool

    async def generate_patch(self, repair_context: dict[str, Any]) -> RawPatchOutput: ...

    async def compile_policy(self, natural_language_rule: str) -> dict[str, Any]: ...


class OpenAICompatibleRepairProvider:
    """Common OpenAI-SDK adapter for OpenRouter (meta/muse-spark-open) and local Muse Glimmer."""

    def __init__(
        self,
        provider_id: str,
        model_name: str,
        local_only_code: bool,
        base_url: str = "",
        api_key: str = "",
        timeout_sec: float = 60.0,
        client: Any | None = None,
    ) -> None:
        self.provider_id = provider_id
        self.model_name = model_name
        self.local_only_code = local_only_code
        self._timeout_sec = timeout_sec
        self._client = client or AsyncOpenAI(
            base_url=base_url,
            api_key=api_key or "local-no-key",
            default_headers={
                "HTTP-Referer": "https://pipeguard.ai",
                "X-Title": "PipeGuard AI",
            },
        )

    async def generate_patch(self, repair_context: dict[str, Any]) -> RawPatchOutput:
        t0 = time.perf_counter()
        locale = str(repair_context.get("locale") or "en")
        completion = await self._client.chat.completions.create(
            model=self.model_name,
            temperature=0.1,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": _repair_system_prompt(locale)},
                {"role": "user", "content": json.dumps(repair_context, default=str)},
            ],
            timeout=self._timeout_sec,
        )
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        raw = json.loads(completion.choices[0].message.content)
        usage = getattr(completion, "usage", None)
        return RawPatchOutput(
            repair_provider=self.provider_id,
            root_cause=str(raw["root_cause"]),
            summary=str(raw["summary"]),
            unified_diff=str(raw["unified_diff"]),
            patched_code=str(raw["patched_code"]),
            generation_latency_ms=latency_ms,
            input_tokens=int(getattr(usage, "prompt_tokens", 0) or 0),
            output_tokens=int(getattr(usage, "completion_tokens", 0) or 0),
        )

    async def compile_policy(self, natural_language_rule: str) -> dict[str, Any]:
        completion = await self._client.chat.completions.create(
            model=self.model_name,
            temperature=0.0,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": POLICY_SYSTEM_PROMPT},
                {"role": "user", "content": natural_language_rule},
            ],
            timeout=self._timeout_sec,
        )
        parsed = json.loads(completion.choices[0].message.content)
        if not isinstance(parsed, dict) or "id" not in parsed or "then" not in parsed:
            raise ValueError("Compiled policy missing required fields 'id' or 'then'")
        return parsed


class RepairProviderRegistry:
    """Switches active RepairProvider at runtime (e.g. OpenRouter <-> local Apache 2.0 Glimmer)."""

    def __init__(self, providers: list[RepairProvider], active_id: str) -> None:
        self._providers: dict[str, RepairProvider] = {p.provider_id: p for p in providers}
        if active_id not in self._providers:
            raise ValueError(f"Unknown repair provider: {active_id}")
        self._active_id = active_id

    @property
    def active(self) -> RepairProvider:
        return self._providers[self._active_id]

    def switch(self, provider_id: str) -> RepairProvider:
        if provider_id not in self._providers:
            raise ValueError(f"Unknown repair provider: {provider_id}")
        self._active_id = provider_id
        return self.active

    def list_metadata(self) -> list[dict[str, Any]]:
        return [
            {
                "id": p.provider_id,
                "model": p.model_name,
                "local_only_code": p.local_only_code,
                "active": p.provider_id == self._active_id,
            }
            for p in self._providers.values()
        ]
