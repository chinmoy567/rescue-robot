"""
Telemetry broadcaster + alert detector.

- Runs at 5 Hz.
- Takes a SharedState snapshot each tick.
- Pushes the snapshot into RingBuffer (for reconnect recovery).
- Evaluates alert thresholds — emits `alert` messages when state crosses them.
- Broadcasts `telemetry` JSON to every connected WebSocket client.

Alert transitions use edge detection (WARN -> NONE, NONE -> WARN, etc.) so
the dashboard doesn't flood with duplicate banners.
"""
from __future__ import annotations

import asyncio
import time
import uuid
from dataclasses import dataclass
from typing import Any, Literal

from starlette.websockets import WebSocket, WebSocketState

from p1_control_server.config import Settings
from p1_control_server.ring_buffer import RingBuffer
from p1_control_server.shared_state import SharedState
from shared.logging_setup import get_logger

log = get_logger(__name__)

Severity = Literal["none", "warning", "critical"]


@dataclass
class AlertState:
    """Tracks the current severity level for one sensor (edge detection)."""
    sensor: str
    current: Severity = "none"


class WsManager:
    """Tracks active WebSocket connections. All methods are async-safe."""

    def __init__(self) -> None:
        self._clients: set[WebSocket] = set()
        self._lock = asyncio.Lock()

    async def add(self, ws: WebSocket) -> None:
        async with self._lock:
            self._clients.add(ws)

    async def remove(self, ws: WebSocket) -> None:
        async with self._lock:
            self._clients.discard(ws)

    async def snapshot_clients(self) -> list[WebSocket]:
        async with self._lock:
            return list(self._clients)

    @property
    def count(self) -> int:
        return len(self._clients)


class TelemetryBroadcaster:
    def __init__(
        self,
        state: SharedState,
        ring: RingBuffer,
        ws_manager: WsManager,
        settings: Settings,
    ):
        self._state = state
        self._ring = ring
        self._ws = ws_manager
        self._settings = settings
        self._rate_hz = settings.telemetry_rate_hz
        self._stop = asyncio.Event()
        self._alerts: dict[str, AlertState] = {
            "gas": AlertState("gas"),
            "temperature": AlertState("temperature"),
            "distance": AlertState("distance"),
            "pir": AlertState("pir"),
        }
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        self._task = asyncio.create_task(self._run(), name="telemetry-broadcaster")

    async def stop(self) -> None:
        self._stop.set()
        if self._task:
            try:
                await asyncio.wait_for(self._task, timeout=2.0)
            except asyncio.TimeoutError:
                self._task.cancel()

    async def _run(self) -> None:
        period = 1.0 / self._rate_hz
        log.info("broadcaster_started", rate_hz=self._rate_hz)
        while not self._stop.is_set():
            tick_start = time.monotonic()
            try:
                await self._tick()
            except Exception as e:
                log.exception("broadcaster_tick_failed", err=str(e))

            # Drift-free sleep
            elapsed = time.monotonic() - tick_start
            sleep_s = max(0.0, period - elapsed)
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=sleep_s)
            except asyncio.TimeoutError:
                pass
        log.info("broadcaster_stopped")

    async def _tick(self) -> None:
        snap = self._state.snapshot()
        snap["server_ts"] = time.time()
        snap["last_telem_age_ms"] = self._state.last_telem_age_ms
        self._state.set_clients_connected(self._ws.count)
        snap["clients_connected"] = self._ws.count

        # Store in ring for reconnect recovery
        self._ring.push(snap)

        # Build the wire message
        msg = {"type": "telemetry", **snap}

        # Detect alerts (edge-triggered)
        alerts = self._evaluate_alerts(snap)

        # Fan out
        to_send: list[dict[str, Any]] = [msg] + alerts
        await self._fanout(to_send)

    def _evaluate_alerts(self, snap: dict[str, Any]) -> list[dict[str, Any]]:
        cfg = self._settings
        out: list[dict[str, Any]] = []

        def _emit(sensor: str, level: Severity, value: float, threshold: float, msg: str) -> None:
            state = self._alerts[sensor]
            if state.current == level:
                return   # no edge, skip
            state.current = level
            if level == "none":
                # Resolution
                out.append({
                    "type": "alert_clear",
                    "sensor": sensor,
                    "ts": snap["server_ts"],
                })
                return
            out.append({
                "type": "alert",
                "alert_id": str(uuid.uuid4()),
                "severity": level,
                "sensor": sensor,
                "value": value,
                "threshold": threshold,
                "message": msg,
                "ts": snap["server_ts"],
            })

        # gas
        gas = snap["gas_raw"]
        if gas >= cfg.gas_crit:
            _emit("gas", "critical", gas, cfg.gas_crit, "H2S above critical threshold")
        elif gas >= cfg.gas_warn:
            _emit("gas", "warning", gas, cfg.gas_warn, "H2S above warning threshold")
        else:
            _emit("gas", "none", gas, cfg.gas_warn, "")

        # temperature
        t = snap["temperature_c"]
        if t >= cfg.temp_crit_c:
            _emit("temperature", "critical", t, cfg.temp_crit_c, "Temperature critical")
        elif t >= cfg.temp_warn_c:
            _emit("temperature", "warning", t, cfg.temp_warn_c, "Temperature warning")
        else:
            _emit("temperature", "none", t, cfg.temp_warn_c, "")

        # distance — only when forward motion is active and distance low
        d = snap["distance_cm"]
        active_forward = (snap["motor_left_dir"] > 0 or snap["motor_right_dir"] > 0)
        if active_forward and d < cfg.dist_crit_cm:
            _emit("distance", "critical", d, cfg.dist_crit_cm, "Obstacle too close")
        elif active_forward and d < cfg.dist_warn_cm:
            _emit("distance", "warning", d, cfg.dist_warn_cm, "Obstacle near")
        else:
            _emit("distance", "none", d, cfg.dist_warn_cm, "")

        # PIR — one-shot (edge from 0->1 in telemetry)
        if snap["pir"] == 1 and self._alerts["pir"].current == "none":
            self._alerts["pir"].current = "warning"
            out.append({
                "type": "alert",
                "alert_id": str(uuid.uuid4()),
                "severity": "warning",
                "sensor": "pir",
                "value": 1,
                "threshold": 1,
                "message": "Motion detected (possible victim)",
                "ts": snap["server_ts"],
            })
        elif snap["pir"] == 0:
            self._alerts["pir"].current = "none"

        return out

    async def _fanout(self, messages: list[dict[str, Any]]) -> None:
        clients = await self._ws.snapshot_clients()
        dead: list[WebSocket] = []
        for ws in clients:
            if ws.client_state != WebSocketState.CONNECTED:
                dead.append(ws)
                continue
            try:
                for msg in messages:
                    await ws.send_json(msg)
            except Exception as e:
                log.info("ws_send_failed_dropping", err=str(e))
                dead.append(ws)
        for ws in dead:
            await self._ws.remove(ws)
