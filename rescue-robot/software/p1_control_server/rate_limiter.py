"""
Token-bucket rate limiter for /api/ice-config.

Key is operator email from Cf Access JWT. 5 requests / minute is enough for
normal browser reloads (SessionGate re-bootstraps on reload) but prevents
someone from farming short-lived credentials to drain the TURN quota.

This is intentionally simple in-memory — we don't need distributed
rate-limiting because there's only one P1 process.
"""
from __future__ import annotations

import threading
import time
from collections import deque
from typing import Deque


class RateLimitExceeded(Exception):
    pass


class PerKeyRateLimiter:
    """Sliding-window counter, per key."""

    def __init__(self, max_per_window: int, window_seconds: float = 60.0):
        self._max = max_per_window
        self._window = window_seconds
        self._lock = threading.Lock()
        self._hits: dict[str, Deque[float]] = {}

    def check(self, key: str) -> None:
        """Raise RateLimitExceeded if this key is over its quota."""
        now = time.monotonic()
        cutoff = now - self._window
        with self._lock:
            q = self._hits.setdefault(key, deque())
            # Evict expired
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= self._max:
                raise RateLimitExceeded(
                    f"rate limit: {len(q)}/{self._max} in {self._window}s"
                )
            q.append(now)

    def gc(self) -> None:
        """Garbage-collect empty queues. Call periodically."""
        now = time.monotonic()
        cutoff = now - self._window
        with self._lock:
            dead_keys = []
            for k, q in self._hits.items():
                while q and q[0] < cutoff:
                    q.popleft()
                if not q:
                    dead_keys.append(k)
            for k in dead_keys:
                del self._hits[k]
