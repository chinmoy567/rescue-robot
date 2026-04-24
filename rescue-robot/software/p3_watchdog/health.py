"""
P3's own /healthz endpoint.

systemd watches P3 via Type=simple (restart on exit), so P3 itself can't
go "zombie". But an external monitor or a sysadmin may want to hit /healthz
for a system-wide status snapshot.

Returns 200 as long as P3's event loop is alive, regardless of P1/P2 health
— those are reported in the JSON body, not in the HTTP status.
"""
from __future__ import annotations

import time

from fastapi import APIRouter

from p3_watchdog.config import Settings
from p3_watchdog.health_poller import HealthPoller
from p3_watchdog.process_manager import ProcessManager
from p3_watchdog.tunnel_monitor import TunnelMonitor
from p3_watchdog.turn_probe import TurnProbe

VERSION = "1.0.0"
START_TS = time.time()


def build_router(
    *,
    settings: Settings,
    manager: ProcessManager,
    health_poller: HealthPoller,
    tunnel: TunnelMonitor,
    turn: TurnProbe,
) -> APIRouter:
    router = APIRouter()

    @router.get("/healthz")
    async def healthz() -> dict:
        def _child_state(name) -> dict:
            mp = manager.get(name)
            snap = health_poller.last_snapshot(name)
            if mp.do_not_respawn:
                state = "fatal"
            elif not mp.is_alive:
                state = "dead"
            elif mp.consecutive_health_fails > 0:
                state = "degraded"
            else:
                state = "healthy"
            return {
                "state": state,
                "pid": mp.proc.pid if mp.proc and mp.is_alive else None,
                "uptime_s": int(mp.uptime_s),
                "strikes": mp.consecutive_health_fails,
                "reported": snap,
            }

        return {
            "status": "ok",
            "version": VERSION,
            "uptime_s": int(time.time() - START_TS),
            "p1": _child_state("p1"),
            "p2": _child_state("p2"),
            "cloudflared": {
                "healthy": tunnel.last_ok,
            },
            "turn": turn.last_state(),
        }

    return router
