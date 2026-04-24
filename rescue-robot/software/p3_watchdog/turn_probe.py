"""
TURN reachability probe.

Every 30 s, TCP-connect to the primary and backup TURN hosts. Write the
result to /run/rescue-robot/turn_status.json using write-to-temp + rename
for atomicity.

P1 reads this file every 5 s and includes `turn_primary_reachable`,
`turn_backup_reachable`, `turn_endpoint_in_use` in every telemetry broadcast,
so the dashboard has an accurate TURN indicator without round-tripping
through the Cloudflare tunnel.
"""
from __future__ import annotations

import asyncio
import json
import os
import socket
import time
from pathlib import Path

from p3_watchdog.config import Settings
from shared.logging_setup import get_logger

log = get_logger(__name__)


class TurnProbe:
    def __init__(self, settings: Settings):
        self._settings = settings
        self._stop = asyncio.Event()
        self._consecutive_both_down = 0
        self._last_state: dict = {}

    def stop(self) -> None:
        self._stop.set()

    async def run(self) -> None:
        path = Path(self._settings.turn_status_file)
        path.parent.mkdir(parents=True, exist_ok=True)

        while not self._stop.is_set():
            primary_ok = await self._tcp_probe(
                self._settings.turn_primary_host,
                self._settings.turn_primary_port,
            )
            backup_ok = False
            if self._settings.turn_backup_host:
                backup_ok = await self._tcp_probe(
                    self._settings.turn_backup_host,
                    self._settings.turn_backup_port,
                )

            if primary_ok:
                endpoint = "primary"
            elif backup_ok:
                endpoint = "backup"
            else:
                endpoint = "none"

            state = {
                "primary_reachable": primary_ok,
                "backup_reachable": backup_ok,
                "endpoint_in_use": endpoint,
                "last_check_ts": time.time(),
            }
            self._last_state = state
            self._write_atomic(path, state)

            if endpoint == "none":
                self._consecutive_both_down += 1
                if self._consecutive_both_down >= self._settings.turn_strikes:
                    log.error("turn_both_endpoints_unreachable",
                              consecutive=self._consecutive_both_down)
            else:
                if self._consecutive_both_down > 0:
                    log.info("turn_recovered", endpoint=endpoint)
                self._consecutive_both_down = 0

            try:
                await asyncio.wait_for(
                    self._stop.wait(),
                    timeout=self._settings.turn_interval_s,
                )
            except asyncio.TimeoutError:
                pass

    def last_state(self) -> dict:
        return dict(self._last_state)

    async def _tcp_probe(self, host: str, port: int, timeout_s: float = 3.0) -> bool:
        loop = asyncio.get_event_loop()
        def _probe() -> bool:
            try:
                with socket.create_connection((host, port), timeout=timeout_s):
                    return True
            except OSError:
                return False
        return await loop.run_in_executor(None, _probe)

    def _write_atomic(self, path: Path, payload: dict) -> None:
        tmp = path.with_suffix(path.suffix + ".tmp")
        try:
            tmp.write_text(json.dumps(payload))
            os.replace(tmp, path)
        except OSError as e:
            log.warning("turn_status_write_failed", err=str(e))
