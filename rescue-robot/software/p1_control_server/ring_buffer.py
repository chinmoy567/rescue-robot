"""
Circular buffer of recent telemetry snapshots.

Size: 300 slots = 60 s at 5 Hz. When a dashboard reconnects after a dropout,
it sends `{"type": "resume_from", "ts": <last_seen_server_ts>}` and P1
responds with every snapshot newer than that timestamp.
"""
from __future__ import annotations

import threading
from collections import deque
from typing import Any, Deque


class RingBuffer:
    def __init__(self, capacity: int = 300):
        self._capacity = capacity
        self._buf: Deque[dict[str, Any]] = deque(maxlen=capacity)
        self._lock = threading.Lock()

    def push(self, snapshot: dict[str, Any]) -> None:
        with self._lock:
            self._buf.append(snapshot)

    def slice_since(self, ts: float) -> list[dict[str, Any]]:
        """Return all snapshots with server_ts > ts, oldest first."""
        with self._lock:
            return [s for s in self._buf if s.get("server_ts", 0.0) > ts]

    def latest(self) -> dict[str, Any] | None:
        with self._lock:
            return self._buf[-1] if self._buf else None

    def __len__(self) -> int:
        with self._lock:
            return len(self._buf)
