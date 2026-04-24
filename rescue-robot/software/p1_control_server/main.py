"""
P1 entry point.

Composition order (matters):
  1. Load settings + configure logging.
  2. Build SharedState, RingBuffer, WsManager.
  3. Open SerialLink (blocks on Arduino handshake — if it fails, exit 3).
  4. Start serial reader thread (lines -> state writer).
  5. Start GPS reader thread.
  6. Start TURN status reader (async task).
  7. Start HeartbeatSender (async task).
  8. Start TelemetryBroadcaster (async task).
  9. Build FastAPI app with routers for /control/ws, /api/ice-config, /healthz.
  10. uvicorn.run() serves forever.

Exit codes (contract with P3's ExitCodePolicy):
  0   clean exit (lock held by another instance — duplicate start)
  1   generic crash
  2   config / validation error
  3   Arduino handshake failure (serial open ok, no response)
  4   Arduino device not present
  100 fatal corrupt config (do not respawn)
"""
from __future__ import annotations

import asyncio
import sys

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from p1_control_server import (
    health,
    ice_config,
    ws_control,
)
from p1_control_server.command_parser import CommandValidator
from p1_control_server.config import get_settings
from p1_control_server.gps_reader import GpsReader
from p1_control_server.heartbeat import HeartbeatSender
from p1_control_server.rate_limiter import PerKeyRateLimiter
from p1_control_server.ring_buffer import RingBuffer
from p1_control_server.serial_link import SerialLink, SerialLinkError
from p1_control_server.shared_state import SharedState
from p1_control_server.telemetry_broadcaster import TelemetryBroadcaster, WsManager
from p1_control_server.turn_status import TurnStatusReader
from shared.cf_access import CfAccessVerifier
from shared.logging_setup import configure_logging, get_logger

log = get_logger(__name__)


async def _lifespan_startup(app: FastAPI) -> None:
    settings = app.state.settings
    state: SharedState = app.state.shared_state
    serial_link: SerialLink = app.state.serial_link
    ring: RingBuffer = app.state.ring
    ws_manager: WsManager = app.state.ws_manager

    # Start reader thread — dispatches lines to state writer on asyncio loop.
    loop = asyncio.get_running_loop()

    def _on_line(line: str) -> None:
        if line == "READY":
            return
        if line.startswith("OK:"):
            return
        fields = line.split(",")
        if len(fields) == 16:
            state.set_from_telemetry_fields(fields)
        else:
            # Short-term debug, not an error (Arduino occasionally echoes banners)
            pass

    serial_link.start_reader(loop, _on_line)

    # GPS reader (own thread)
    gps = GpsReader(settings.gps_device, settings.gps_baud, state)
    gps.start()
    app.state.gps_reader = gps

    # TURN status file reader (async task)
    turn_reader = TurnStatusReader(settings.turn_status_file, state)
    turn_reader.start()
    app.state.turn_status_reader = turn_reader

    # Heartbeat sender (async task)
    heartbeat = HeartbeatSender(serial_link, settings.heartbeat_interval_ms)
    heartbeat.start()
    app.state.heartbeat = heartbeat

    # Telemetry broadcaster (async task)
    broadcaster = TelemetryBroadcaster(state, ring, ws_manager, settings)
    broadcaster.start()
    app.state.broadcaster = broadcaster

    log.info("p1_started",
             p1_host=settings.p1_host, p1_port=settings.p1_port,
             arduino=settings.arduino_device, gps=settings.gps_device)


async def _lifespan_shutdown(app: FastAPI) -> None:
    log.info("p1_shutting_down")
    await app.state.broadcaster.stop()
    await app.state.heartbeat.stop()
    await app.state.turn_status_reader.stop()
    app.state.gps_reader.stop()
    await app.state.serial_link.close()


def build_app(settings, serial_link, state, ring, ws_manager, verifier, limiter, validator) -> FastAPI:
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await _lifespan_startup(app)
        try:
            yield
        finally:
            await _lifespan_shutdown(app)

    app = FastAPI(
        title="rescue-robot-p1",
        version=health.VERSION,
        lifespan=lifespan,
    )

    # CORS: dashboard is on Vercel (different origin); browser sends
    # credentials (Cloudflare cookie) — hence allow_credentials=True.
    # In production, replace "*" with the exact dashboard origin.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["https://dashboard.example.com", "http://localhost:5173"],
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )

    # Stash dependencies on app.state so lifespan can reach them
    app.state.settings = settings
    app.state.serial_link = serial_link
    app.state.shared_state = state
    app.state.ring = ring
    app.state.ws_manager = ws_manager

    # Routers — heartbeat is attached in lifespan after it's instantiated;
    # ws_control needs it, so we build ws_control router with a late binding.
    app.include_router(health.build_router(
        state=state, serial_link=serial_link, ws_manager=ws_manager,
    ))
    app.include_router(ice_config.build_router(
        settings=settings, verifier=verifier, limiter=limiter,
    ))

    # For ws_control we need the heartbeat sender; we build the router once
    # heartbeat exists. We use a startup hook to register it late.
    @app.on_event("startup")
    async def _late_routers() -> None:
        app.include_router(ws_control.build_router(
            settings=settings,
            verifier=verifier,
            validator=validator,
            serial_link=serial_link,
            ring=ring,
            ws_manager=ws_manager,
            heartbeat=app.state.heartbeat,
        ))

    return app


async def _bootstrap_serial(settings) -> SerialLink:
    import os
    if not os.path.exists(settings.arduino_device):
        log.error("arduino_device_missing", path=settings.arduino_device)
        sys.exit(4)

    link = SerialLink(settings.arduino_device, settings.arduino_baud)
    try:
        await link.open()
    except SerialLinkError as e:
        log.error("arduino_handshake_failed", err=str(e))
        sys.exit(3)
    return link


def main() -> None:
    try:
        settings = get_settings()
    except Exception as e:
        print(f"FATAL: config load failed: {e}", file=sys.stderr)
        sys.exit(100)

    configure_logging("p1", level=settings.log_level)

    # CPU-bound stuff happens synchronously in asyncio; we bootstrap the
    # serial handshake as the first awaitable before starting uvicorn.
    state = SharedState()
    ring = RingBuffer(settings.ring_buffer_size)
    ws_manager = WsManager()

    serial_link = asyncio.run(_bootstrap_serial(settings))

    verifier = CfAccessVerifier(
        team_domain=f"{settings.cf_access_team}.cloudflareaccess.com",
        audience=settings.cf_access_aud,
    )
    limiter = PerKeyRateLimiter(
        max_per_window=settings.ice_config_rate_per_min,
        window_seconds=60.0,
    )
    validator = CommandValidator(state, settings.min_safe_distance_cm)

    app = build_app(settings, serial_link, state, ring, ws_manager, verifier, limiter, validator)

    uvicorn.run(
        app,
        host=settings.p1_host,
        port=settings.p1_port,
        log_config=None,         # we've configured our own structlog
        access_log=False,        # quiet; use structlog for what we care about
        ws_ping_interval=20.0,
        ws_ping_timeout=10.0,
    )


if __name__ == "__main__":
    main()
