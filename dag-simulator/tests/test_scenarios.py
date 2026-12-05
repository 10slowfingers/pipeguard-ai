from __future__ import annotations

import json
from typing import Any

import httpx

from simulator.main import run_simulator
from simulator.scenarios import (
    build_demo_showcase_batch,
    fct_revenue_failing_repair,
    fct_revenue_passing_repair,
    fraud_volume_spike,
    iter_demo_stream,
    marketing_overprovisioned,
    saturday_non_finance_spike,
    untagged_stg_orders_spike,
)


def test_demo_showcase_batch_covers_all_core_scenes_with_demo_source_mode() -> None:
    batch = build_demo_showcase_batch()
    assert len(batch) == 6
    assert all(ev["source_mode"] == "demo" for ev in batch)

    # 1. Fraud vs 2. Marketing contrast
    assert batch[0]["dbt_model"] == "fraud_features"
    assert batch[0]["sla"]["business_criticality"] == "critical"
    assert batch[1]["dbt_model"] == "marketing_weekly"
    assert batch[1]["sla"]["business_criticality"] == "deferrable"

    # 3. Untagged stg_orders intentionally omits high criticality so manifest.json upgrades it
    assert batch[2]["dbt_model"] == "stg_orders"
    assert batch[2]["sla"]["business_criticality"] == "low"
    assert batch[2]["sla"]["breach_cost_per_hour"] == 0.0

    # 4. Saturday non-finance spike triggers YAML policy override
    assert batch[3]["timestamp"].startswith("2026-12-05")
    assert batch[3]["domain"] != "finance"

    # 5. Passing repair (schema drift rename) & 6. Failing repair (unresolvable SQL)
    passing = batch[4]
    failing = batch[5]
    assert passing["hook_phase"] == "on_failure"
    assert passing["error_context"]["schema_diff"]["renamed_columns"] == {
        "gross_amt_usd": "gross_amount_usd"
    }
    assert failing["hook_phase"] == "on_failure"
    assert failing["error_context"]["schema_diff"] is None


def test_iter_demo_stream_yields_showcase_then_respects_repair_ratio() -> None:
    stream = iter_demo_stream(repair_ratio=0.05)
    events = [next(stream) for _ in range(46)]
    # First 6 are showcase, next 40 follow ~5% repair ratio (2 repair events)
    tail = events[6:]
    repair_count = sum(1 for ev in tail if ev["hook_phase"] == "on_failure")
    assert repair_count == 2
    assert len({ev["idempotency_key"] for ev in events}) == len(events)


async def test_run_simulator_posts_with_ingest_key_and_stops_at_max_events() -> None:
    sent: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["X-PipeGuard-Key"] == "demo-key"
        sent.append(json.loads(request.content))
        return httpx.Response(201, json={"decision": {"action": "RUN_NOW"}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        count = await run_simulator(
            api_url="http://pipeguard-api:8000/api/v1/events",
            ingest_key="demo-key",
            interval_sec=0.0,
            repair_ratio=0.05,
            max_events=6,
            http_client=client,
        )

    assert count == 6
    assert len(sent) == 6
    assert [ev["dbt_model"] for ev in sent[:3]] == [
        "fraud_features",
        "marketing_weekly",
        "stg_orders",
    ]
