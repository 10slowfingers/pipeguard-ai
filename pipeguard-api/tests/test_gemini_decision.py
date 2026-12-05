import asyncio
import time
from types import SimpleNamespace

import pytest

from app.providers.base import sanitize_metadata_for_decision
from app.providers.gemini_decision import GeminiDecisionProvider


class _StubDecisionsAPI:
    def __init__(self, delay_sec: float = 0.0) -> None:
        self.delay_sec = delay_sec
        self.last_call: dict | None = None

    def create(self, **kwargs):
        if self.delay_sec:
            time.sleep(self.delay_sec)
        self.last_call = kwargs
        if "is_code_error" in kwargs["questions"]:
            return SimpleNamespace(
                answers={
                    "is_code_error": SimpleNamespace(probability=0.95, confidence=0.93),
                }
            )
        return SimpleNamespace(
            answers={
                "breach_run_now": SimpleNamespace(probability=0.62, confidence=0.94),
                "breach_defer": SimpleNamespace(probability=0.98, confidence=0.97),
                "breach_downgrade": SimpleNamespace(probability=0.89, confidence=0.95),
                "breach_scale_up": SimpleNamespace(probability=0.04, confidence=0.96),
                "sla_risk_score": SimpleNamespace(score=4.45, confidence=0.92),
            }
        )


def test_sanitizer_strips_source_code_and_error_context_before_layer1() -> None:
    raw = {
        "dag_id": "finance_daily",
        "task_id": "fct_revenue",
        "domain": "finance",
        "error_context": {
            "error_class": "DatabaseError",
            "traceback": "column gross_amt_usd does not exist",
            "source_code": "SELECT SUM(gross_amt_usd) FROM secret_table",
        },
        "nested": {"source_code": "DROP TABLE nope", "safe_metric": 42},
    }

    cleaned = sanitize_metadata_for_decision(raw)
    serialized = str(cleaned)

    assert "secret_table" not in serialized
    assert "gross_amt_usd" not in serialized
    assert "error_context" not in cleaned
    assert cleaned["nested"] == {"safe_metric": 42}


async def test_gemini_pre_flight_sends_only_metadata_and_returns_zero_output_tokens() -> None:
    stub_api = _StubDecisionsAPI()
    stub_client = SimpleNamespace(decisions=stub_api)
    provider = GeminiDecisionProvider(client=stub_client, timeout_sec=0.35)

    out = await provider.evaluate_pre_flight(
        {
            "dag_id": "risk_hourly",
            "dbt_model": "fraud_features",
            "error_context": {"source_code": "SELECT secret FROM private_tbl"},
        }
    )

    assert stub_api.last_call is not None
    assert "private_tbl" not in stub_api.last_call["input"]
    assert "is_code_error" not in stub_api.last_call["questions"]
    assert out.output_tokens == 0
    assert out.sla_risk_score == pytest.approx(8.9)
    assert out.probs["SCALE_UP"].breach_prob == pytest.approx(0.04)
    assert out.probs["RUN_NOW"].confidence == pytest.approx(0.94)


async def test_gemini_pre_flight_enforces_350ms_timeout() -> None:
    stub_client = SimpleNamespace(decisions=_StubDecisionsAPI(delay_sec=0.5))
    provider = GeminiDecisionProvider(client=stub_client, timeout_sec=0.1)

    with pytest.raises(asyncio.TimeoutError):
        await provider.evaluate_pre_flight({"dag_id": "risk_hourly"})


async def test_gemini_failure_check_asks_only_is_code_error() -> None:
    stub_api = _StubDecisionsAPI()
    stub_client = SimpleNamespace(decisions=stub_api)
    provider = GeminiDecisionProvider(client=stub_client)

    check = await provider.evaluate_failure(
        {"dag_id": "finance_daily", "event_type": "SCHEMA_DRIFT", "source_code": "SECRET"}
    )

    assert stub_api.last_call is not None
    assert list(stub_api.last_call["questions"].keys()) == ["is_code_error"]
    assert "SECRET" not in stub_api.last_call["input"]
    assert check.is_code_error is True
    assert check.confidence == pytest.approx(0.93)
