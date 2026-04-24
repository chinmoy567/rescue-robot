"""
Health poller — HTTP GET /healthz on each managed service.

Counts consecutive failures. After N strikes, asks ProcessManager to
SIGKILL + respawn (frozen detection). N is configurable; default 3.

Failure definition:
  - Request timeout
  - Connection refused
  - Non-2xx response

HTTP 503 (from /healthz when the service reports status=error) also counts
as a failure, because P1 returns 503 when its Arduino serial link is down —
in that state a restart of P1 (which re-opens the serial port and re-does
the DTR reset) is exactly the right remedy.
"""
from __future__ import annotations

import asyncio

import httpx

from p3_watchdog.config import Settings
from p3_watchdog.process_manager import ProcessManager, ServiceName
from shared.logging_setup import get_logger

log = get_logger(__name__)


class HealthPoller:
    def __init__(
        self,
        settings: Settings,
        manager: ProcessManager,
        urls: dict[ServiceName, str],
    ):
        self._settings = settings
        self._manager = manager
        self._urls = urls
        self._stop = asyncio.Event()
        self._last_snapshot: dict[ServiceName, dict] = {}

    async def run(self) -> None:
        # One client shared across all polls — connection pooling
        async with httpx.AsyncClient(timeout=5.0) as client:
            while not self._stop.is_set():
                for name, url in self._urls.items():
                    await self._poll_once(client, name, url)
                try:
                    await asyncio.wait_for(
                        self._stop.wait(),
                        timeout=self._settings.health_interval_s,
                    )
                except asyncio.TimeoutError:
                    pass

    def stop(self) -> None:
        self._stop.set()

    def last_snapshot(self, name: ServiceName) -> dict:
        return self._last_snapshot.get(name, {})

    async def _poll_once(
        self,
        client: httpx.AsyncClient,
        name: ServiceName,
        url: str,
    ) -> None:
        mp = self._manager.get(name)
        if not mp.is_alive:
            # Don't poll a dead process — liveness check will handle spawn
            mp.consecutive_health_fails = 0
            return

        try:
            resp = await client.get(url)
            ok = 200 <= resp.status_code < 300
            if ok:
                mp.consecutive_health_fails = 0
                try:
                    self._last_snapshot[name] = resp.json()
                except ValueError:
                    self._last_snapshot[name] = {"status": "ok"}
            else:
                mp.consecutive_health_fails += 1
                log.warning(
                    "health_bad_status",
                    service=name,
                    code=resp.status_code,
                    strikes=mp.consecutive_health_fails,
                )
        except (httpx.RequestError, asyncio.TimeoutError) as e:
            mp.consecutive_health_fails += 1
            log.warning(
                "health_unreachable",
                service=name,
                err=str(e),
                strikes=mp.consecutive_health_fails,
            )

        if mp.consecutive_health_fails >= self._settings.frozen_strikes:
            log.error(
                "frozen_detected",
                service=name,
                strikes=mp.consecutive_health_fails,
            )
            # Reset so we don't trigger multiple kills
            mp.consecutive_health_fails = 0
            await self._manager.kill_and_respawn(name, reason="frozen")
