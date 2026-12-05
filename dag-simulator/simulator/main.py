import asyncio
import os


async def main() -> None:
    interval = float(os.getenv("SIMULATOR_INTERVAL_SEC", "3.5"))
    target = os.getenv("PIPEGUARD_API_URL", "http://pipeguard-api:8000/api/v1/events")
    print(f"dag-simulator ready (target={target}, interval={interval}s)")
    while True:
        await asyncio.sleep(interval)


if __name__ == "__main__":
    asyncio.run(main())
