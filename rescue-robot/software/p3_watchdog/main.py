"""
P3 entry point.

Startup:
  1. Load settings, configure logging.
  2. Wait for device prerequisites (Arduino, camera).
  3. Build ProcessManager with P1 and P2 specs.
  4. Spawn both children in parallel.
  5. Build HealthPoller, TurnProbe, TunnelMonitor.
  6. Launch all periodic tasks + the /healthz uvicorn server.
  7. Wait for SIGTERM/SIGINT.
  8. Shut down children, then exit cleanly.

P3 never exits voluntarily. systemd restarts it on crash.
"""
from __future__ import annotations

import asyncio
import signal
import sys
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI

from p3_watchdog import health
from p3_watchdog.config import get_settings
from p3_watchdog.health_poller import HealthPoller
from p3_watchdog.prereqs import wait_for_prereqs
from p3_watchdog.process_manager import ProcessManager, ServiceSpec
from p3_watchdog.tunnel_monitor import TunnelMonitor
from p3_watchdog.turn_probe import TurnProbe
from shared.logging_setup import configure_logging, get_logger

log = get_logger(__name__)


async def _liveness_loop(manager: ProcessManager, interval_s: int, stop: asyncio.Event) -> None:
    while not stop.is_set():
        try:
            await manager.check_liveness()
        except Exception as e:
            log.exception("liveness_loop_err", err=str(e))
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval_s)
        except asyncio.TimeoutError:
            pass


async def _run_all(app: FastAPI, settings) -> None:
    # Extract built state
    manager: ProcessManager = app.state.manager
    poller: HealthPoller = app.state.poller
    turn: TurnProbe = app.state.turn
    tunnel: TunnelMonitor = app.state.tunnel
    stop: asyncio.Event = app.state.stop

    # Kick off subsystems
    poller_task = asyncio.create_task(poller.run(), name="health-poller")
    turn_task = asyncio.create_task(turn.run(), name="turn-probe")
    tunnel_task = asyncio.create_task(tunnel.run(), name="tunnel-monitor")
    liveness_task = asyncio.create_task(
        _liveness_loop(manager, settings.liveness_interval_s, stop),
        name="liveness-loop",
    )

    # uvicorn server for /healthz
    cfg = uvicorn.Config(
        app,
        host=settings.p3_host,
        port=settings.p3_port,
        log_config=None,
        access_log=False,
    )
    server = uvicorn.Server(cfg)
    server_task = asyncio.create_task(server.serve(), name="p3-http")

    # Wait for stop signal
    await stop.wait()

    log.info("shutdown_initiated")

    # Stop background tasks
    poller.stop()
    turn.stop()
    tunnel.stop()
    server.should_exit = True

    tasks = [poller_task, turn_task, tunnel_task, liveness_task, server_task]
    await asyncio.gather(*tasks, return_exceptions=True)

    # Shut down children
    await manager.shutdown()


def _install_signal_handlers(stop: asyncio.Event) -> None:
    loop = asyncio.get_event_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)


async def _amain() -> None:
    try:
        settings = get_settings()
    except Exception as e:
        print(f"FATAL: config load failed: {e}", file=sys.stderr)
        sys.exit(100)

    configure_logging("p3", level=settings.log_level)
    log.info("p3_booting")

    # Wait for devices to show up
    await wait_for_prereqs(settings, timeout_s=60.0)

    # Build manager and spawn children in parallel
    specs = [
        ServiceSpec(
            name="p1",
            module="p1_control_server.main",
            cwd=settings.software_dir,
            python_bin=settings.python_bin,
            health_url=settings.p1_health_url,
        ),
        ServiceSpec(
            name="p2",
            module="p2_media_server.main",
            cwd=settings.software_dir,
            python_bin=settings.python_bin,
            health_url=settings.p2_health_url,
        ),
    ]
    manager = ProcessManager(specs)
    manager.spawn("p1", reason="initial")
    manager.spawn("p2", reason="initial")

    poller = HealthPoller(
        settings,
        manager,
        urls={"p1": settings.p1_health_url, "p2": settings.p2_health_url},
    )
    turn = TurnProbe(settings)
    tunnel = TunnelMonitor(settings)
    stop = asyncio.Event()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield

    app = FastAPI(title="rescue-robot-p3", version=health.VERSION, lifespan=lifespan)
    app.state.manager = manager
    app.state.poller = poller
    app.state.turn = turn
    app.state.tunnel = tunnel
    app.state.stop = stop
    app.include_router(health.build_router(
        settings=settings, manager=manager,
        health_poller=poller, tunnel=tunnel, turn=turn,
    ))

    _install_signal_handlers(stop)
    await _run_all(app, settings)


def main() -> None:
    try:
        asyncio.run(_amain())
    except KeyboardInterrupt:
        sys.exit(0)


if __name__ == "__main__":
    main()
