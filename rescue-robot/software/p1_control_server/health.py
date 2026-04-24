"""
/healthz — P3 polls this every 10 s.

Returns 200 when status ∈ {ok, degraded}, 503 when status == error.
"""
from __future__ import annotations

import time

from fastapi import APIRouter, Response

from p1_control_server.serial_link import SerialLink
from p1_control_server.shared_state import SharedState
from p1_control_server.telemetry_broadcaster import WsManager

VERSION = "1.0.0"
START_TS = time.time()


def build_router(
    *,
    state: SharedState,
    serial_link: SerialLink,
    ws_manager: WsManager,
) -> APIRouter:
    router = APIRouter()

    @router.get("/healthz")
    async def healthz(response: Response) -> dict:
        age_ms = state.last_telem_age_ms
        serial_ok = serial_link.is_connected

        if not serial_ok:
            status_str = "error"
        elif age_ms > 5000:
            status_str = "error"
        elif age_ms > 1000:
            status_str = "degraded"
        else:
            status_str = "ok"

        if status_str == "error":
            response.status_code = 503

        return {
            "status": status_str,
            "serial_connected": serial_ok,
            "last_telem_age_ms": age_ms,
            "gps_fix": state.gps_fix,
            "gps_sats": state.gps_sats,
            "clients_connected": ws_manager.count,
            "uptime_s": int(time.time() - START_TS),
            "version": VERSION,
        }

    return router
