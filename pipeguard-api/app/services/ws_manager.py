from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import WebSocket


class WSManager:
    """Broadcasts sequenced WSEventEnvelope messages to connected Control Tower clients."""

    def __init__(self) -> None:
        self._connections: set[WebSocket] = set()
        self._sequence: int = 0

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self._connections.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self._connections.discard(ws)

    async def broadcast(self, event_type: str, payload: Any) -> None:
        if not self._connections:
            return
        self._sequence += 1
        envelope = {
            "type": event_type,
            "sequence": self._sequence,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "payload": payload,
        }
        dead: list[WebSocket] = []
        for ws in list(self._connections):
            try:
                await ws.send_json(envelope)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._connections.discard(ws)
