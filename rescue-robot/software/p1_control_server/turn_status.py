"""
Read TURN status file written atomically by P3.

The file lives at /run/rescue-robot/turn_status.json (tmpfs; no SD card wear).
P3 writes it every 30 s using write-to-temp + rename (atomic). P1 polls it
every 5 s — which is fine because status doesn't change faster than P3 can
observe it.
"""
from __future__ import annotations

import asyncio
import json
import os
import time
from pathlib import Path

from p1_control_server.shared_state import SharedState
from shared.logging_setup import get_logger

log = get_logger(__name__)


class TurnStatusReader:
    def __init__(self, path: str, state: SharedState, poll_interval_s: float = 5.0):
        self._path = Path(path)
        self._state = state
        self._poll_interval_s = poll_interval_s
        self._stop = asyncio.Event()
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        self._task = asyncio.create_task(self._run(), name="turn-status-reader")

    async def stop(self) -> None:
        self._stop.set()
        if self._task:
            try:
                await asyncio.wait_for(self._task, timeout=1.0)
            except asyncio.TimeoutError:
                self._task.cancel()

    async def _run(self) -> None:
        while not self._stop.is_set():
            try:
                if self._path.exists():
                    data = json.loads(self._path.read_text())
                    self._state.set_turn_status(
                        primary=bool(data.get("primary_reachable", False)),
                        backup=bool(data.get("backup_reachable", False)),
                        endpoint=str(data.get("endpoint_in_use", "none")),
                        check_ts=float(data.get("last_check_ts", 0.0)),
                    )
            except (json.JSONDecodeError, OSError) as e:
                log.debug("turn_status_read_failed", err=str(e))

            try:
                await asyncio.wait_for(self._stop.wait(), timeout=self._poll_interval_s)
            except asyncio.TimeoutError:
                pass
