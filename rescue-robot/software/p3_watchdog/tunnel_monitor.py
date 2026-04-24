"""
Cloudflare tunnel monitor.

Two-step check:
  1. systemctl is-active cloudflared  (is the daemon running at all?)
  2. HTTP GET http://127.0.0.1:2000/ready  (is it serving?)

If either fails twice in a row (i.e. over 2 minutes), restart cloudflared
via `sudo systemctl restart cloudflared`. The rescue-robot user has a
sudoers entry permitting this exact command only.
"""
from __future__ import annotations

import asyncio
import subprocess

import httpx

from p3_watchdog.config import Settings
from shared.logging_setup import get_logger

log = get_logger(__name__)


class TunnelMonitor:
    def __init__(self, settings: Settings):
        self._settings = settings
        self._stop = asyncio.Event()
        self._fail_count = 0
        self._last_ok = False

    def stop(self) -> None:
        self._stop.set()

    async def run(self) -> None:
        async with httpx.AsyncClient(timeout=3.0) as client:
            while not self._stop.is_set():
                ok = await self._check_once(client)
                self._last_ok = ok
                if ok:
                    self._fail_count = 0
                else:
                    self._fail_count += 1
                    if self._fail_count >= self._settings.tunnel_strikes:
                        await self._restart()
                        self._fail_count = 0

                try:
                    await asyncio.wait_for(
                        self._stop.wait(),
                        timeout=self._settings.tunnel_interval_s,
                    )
                except asyncio.TimeoutError:
                    pass

    @property
    def last_ok(self) -> bool:
        return self._last_ok

    async def _check_once(self, client: httpx.AsyncClient) -> bool:
        # Step 1: systemd
        try:
            r = subprocess.run(
                ["systemctl", "is-active", "cloudflared"],
                capture_output=True,
                timeout=2.0,
                text=True,
            )
            if r.stdout.strip() != "active":
                log.warning("cloudflared_not_active", status=r.stdout.strip())
                return False
        except (subprocess.TimeoutExpired, FileNotFoundError) as e:
            log.warning("systemctl_check_failed", err=str(e))
            return False

        # Step 2: metrics endpoint
        try:
            resp = await client.get(self._settings.cloudflared_metrics_url)
            return 200 <= resp.status_code < 300
        except httpx.RequestError as e:
            log.debug("cloudflared_metrics_unreachable", err=str(e))
            return False

    async def _restart(self) -> None:
        log.warning("restarting_cloudflared")
        try:
            subprocess.run(
                ["sudo", "-n", "/bin/systemctl", "restart", "cloudflared"],
                timeout=10.0,
                check=False,
            )
        except subprocess.TimeoutExpired:
            log.error("cloudflared_restart_timed_out")
        except Exception as e:
            log.error("cloudflared_restart_failed", err=str(e))
