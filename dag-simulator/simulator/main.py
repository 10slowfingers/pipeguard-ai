from __future__ import annotations

import argparse
import asyncio
import os

import httpx

from simulator.scenarios import iter_demo_stream


async def run_simulator(
    *,
    api_url: str,
    ingest_key: str,
    interval_sec: float = 3.5,
    repair_ratio: float = 0.05,
    max_events: int | None = None,
    http_client: httpx.AsyncClient | None = None,
) -> int:
    headers = {"Content-Type": "application/json"}
    if ingest_key:
        headers["X-PipeGuard-Key"] = ingest_key

    stream = iter_demo_stream(repair_ratio=repair_ratio)
    sent = 0
    owns_client = http_client is None
    client = http_client or httpx.AsyncClient(timeout=30.0)

    try:
        while max_events is None or sent < max_events:
            event = next(stream)
            try:
                res = await client.post(api_url, json=event, headers=headers)
                action = (res.json().get("decision") or {}).get("action", "?") if res.is_success else f"HTTP {res.status_code}"
                print(
                    f"[dag-simulator] #{sent + 1} {event['hook_phase']} "
                    f"{event['dag_id']}/{event['task_id']} -> {action}",
                    flush=True,
                )
            except Exception as exc:
                print(f"[dag-simulator] send error: {exc}", flush=True)

            sent += 1
            if max_events is None or sent < max_events:
                if interval_sec > 0:
                    await asyncio.sleep(interval_sec)
    finally:
        if owns_client:
            await client.aclose()

    return sent


async def main() -> None:
    parser = argparse.ArgumentParser(description="PipeGuard AI demo event simulator")
    parser.add_argument("--once", action="store_true", help="Send the 6-event showcase batch and exit")
    parser.add_argument("--count", type=int, default=None, help="Maximum events to emit before exiting")
    args = parser.parse_args()

    max_events = 6 if args.once else args.count
    api_url = os.getenv("PIPEGUARD_API_URL", "http://pipeguard-api:8000/api/v1/events")
    ingest_key = os.getenv("PIPEGUARD_INGEST_KEY", "")
    interval = float(os.getenv("SIMULATOR_INTERVAL_SEC", "3.5"))
    repair_ratio = float(os.getenv("REPAIR_EVENT_RATIO", "0.05"))

    print(
        f"dag-simulator started (target={api_url}, interval={interval}s, repair_ratio={repair_ratio})",
        flush=True,
    )
    await run_simulator(
        api_url=api_url,
        ingest_key=ingest_key,
        interval_sec=interval,
        repair_ratio=repair_ratio,
        max_events=max_events,
    )


if __name__ == "__main__":
    asyncio.run(main())
