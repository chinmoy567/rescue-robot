"""
Arduino heartbeat task.

If no motor/servo command is sent in the last heartbeat_interval_ms, P1 sends
"H\n" to Arduino to keep the dead-man timer from expiring.

Why this matters: an operator who just looks at the dashboard without
touching controls would otherwise see the robot go into dead-man stop every
2 s and re-arm on next command — disarming between cell-tower handovers or
brief network pauses isn't the bug we're avoiding; the bug is the operator
misinterpreting dead-man stops as a system fault.

We still WANT the dead-man to fire when P1 itself is down. P1 sending
heartbeats from its own loop doesn't weaken that — if P1 crashes, no
heartbeats, and the timer expires correctly.
"""
from __future__ import annotations

import asyncio
import time


class HeartbeatSender:
    def __init__(self, serial_link, interval_ms: int):
        self._link = serial_link
        self._interval_s = interval_ms / 1000.0
        self._last_activity_ts = 0.0
        self._stop = asyncio.Event()
        self._task: asyncio.Task | None = None

    def note_activity(self) -> None:
        """Call whenever a command is sent. Postpones the next heartbeat."""
        self._last_activity_ts = time.monotonic()

    def start(self) -> None:
        self._task = asyncio.create_task(self._run(), name="heartbeat-sender")

    async def stop(self) -> None:
        self._stop.set()
        if self._task:
            try:
                await asyncio.wait_for(self._task, timeout=1.0)
            except asyncio.TimeoutError:
                self._task.cancel()

    async def _run(self) -> None:
        while not self._stop.is_set():
            now = time.monotonic()
            since = now - self._last_activity_ts
            if since >= self._interval_s:
                self._link.write_line("H")
                self._last_activity_ts = now
            # Sleep until either interval elapses since last send, or shutdown
            sleep_s = max(0.05, self._interval_s - since + 0.01)
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=sleep_s)
            except asyncio.TimeoutError:
                pass
