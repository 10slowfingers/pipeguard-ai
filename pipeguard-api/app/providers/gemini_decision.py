from __future__ import annotations

import asyncio
import json
import time
from typing import Any

from google import genai

from app.providers.base import (
    FailureEvaluation,
    PreFlightEvaluation,
    sanitize_metadata_for_decision,
)
from app.services.cost_formula import ActionProbability

PRE_FLIGHT_QUESTIONS: dict[str, dict[str, Any]] = {
    "breach_run_now": {
        "type": "noul",
        "instructions": "Görev mevcut kaynakla şimdi çalışırsa SLA ihlali olur mu?",
    },
    "breach_defer": {
        "type": "noul",
        "instructions": "Görev ucuz zaman penceresine ertelenirse SLA ihlali olur mu?",
    },
    "breach_downgrade": {
        "type": "noul",
        "instructions": "Görev bir alt compute katmanında çalışırsa SLA ihlali olur mu?",
    },
    "breach_scale_up": {
        "type": "noul",
        "instructions": "Görev bir üst compute katmanına çıkarılırsa yine de SLA ihlali olur mu?",
    },
    "sla_risk_score": {
        "type": "score",
        "instructions": "Bu olayın kritik SLA riskini 0-5 sıralı rubrik üzerinde derecelendir.",
        "criteria": [
            "0 - Sıfır risk: Önemsiz arka plan görevi.",
            "1 - Çok düşük risk: Erteleme veya küçültme SLA'yı etkilemez.",
            "2 - Düşük-orta risk: Copilot otomatik optimizasyon sınırında.",
            "3 - Orta-yüksek risk: İç raporlama tabloları gecikebilir.",
            "4 - Yüksek risk: Kritik iş birimi SLA ihlali olasılığı yüksek.",
            "5 - Kritik risk: Canlı finans/fraud sisteminde acil SLA ihlali.",
        ],
    },
}

FAILURE_QUESTIONS: dict[str, dict[str, Any]] = {
    "is_code_error": {
        "type": "noul",
        "instructions": "Bu olay şema değişikliği, SQL veya bellek kaynaklı bir kod hatası mı?",
    },
}


def _noul_prob(answer: Any) -> float:
    return float(answer.noul if hasattr(answer, "noul") else answer.probability)


class GeminiDecisionProvider:
    """Layer 1 DecisionProvider using google-genai Decisions API (0 output tokens, metadata only)."""

    def __init__(
        self,
        api_key: str = "",
        model: str = "gemini-decision-1",
        timeout_sec: float = 0.35,
        client: Any | None = None,
    ) -> None:
        self.provider_name = model
        self._model = model
        self._timeout_sec = timeout_sec
        self._client = client or genai.Client(
            api_key=api_key,
            http_options={"api_version": "v1beta"},
        )

    async def evaluate_pre_flight(self, metadata: dict[str, Any]) -> PreFlightEvaluation:
        safe_json = json.dumps(sanitize_metadata_for_decision(metadata), default=str)
        t0 = time.perf_counter()
        result = await asyncio.wait_for(
            asyncio.to_thread(
                self._client.decisions.create,
                model=self._model,
                input=safe_json,
                questions=PRE_FLIGHT_QUESTIONS,
            ),
            timeout=self._timeout_sec,
        )
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        ans = result.answers

        probs = {
            "RUN_NOW": ActionProbability(_noul_prob(ans["breach_run_now"]), float(ans["breach_run_now"].confidence)),
            "DEFER": ActionProbability(_noul_prob(ans["breach_defer"]), float(ans["breach_defer"].confidence)),
            "DOWNGRADE": ActionProbability(_noul_prob(ans["breach_downgrade"]), float(ans["breach_downgrade"].confidence)),
            "SCALE_UP": ActionProbability(_noul_prob(ans["breach_scale_up"]), float(ans["breach_scale_up"].confidence)),
        }
        sla_risk = round(float(ans["sla_risk_score"].score) * 2.0, 2)
        return PreFlightEvaluation(
            provider_name=self.provider_name,
            probs=probs,
            sla_risk_score=sla_risk,
            latency_ms=latency_ms,
            output_tokens=0,
        )

    async def evaluate_failure(self, metadata: dict[str, Any]) -> FailureEvaluation:
        safe_json = json.dumps(sanitize_metadata_for_decision(metadata), default=str)
        t0 = time.perf_counter()
        result = await asyncio.wait_for(
            asyncio.to_thread(
                self._client.decisions.create,
                model=self._model,
                input=safe_json,
                questions=FAILURE_QUESTIONS,
            ),
            timeout=max(self._timeout_sec, 5.0),
        )
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        ans = result.answers["is_code_error"]
        return FailureEvaluation(
            provider_name=self.provider_name,
            is_code_error=_noul_prob(ans) >= 0.5,
            confidence=float(ans.confidence),
            latency_ms=latency_ms,
            output_tokens=0,
        )
