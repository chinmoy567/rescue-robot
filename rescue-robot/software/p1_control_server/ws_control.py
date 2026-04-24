"""
/control/ws — the single WebSocket for commands and telemetry.

Each connection gets:
  - Its own MotorRateState (so rate-limiting is per-operator-tab)
  - Membership in the TelemetryBroadcaster's fan-out set
  - An auth check at handshake time (Cf Access JWT from header or cookie)

Cloudflare Access injects Cf-Access-Jwt-Assertion into upgrade requests the
same way it does for regular HTTP. No cookies are needed for authentication.
"""
from __future__ import annotations

import asyncio
import time
from typing import Awaitable, Callable

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status

from p1_control_server.command_parser import (
    CommandValidator,
    HeartbeatCommand,
    MotorCommand,
    MotorRateState,
    Rejected,
    ResumeFromCommand,
    ServoCommand,
    EstopCommand,
)
from p1_control_server.config import Settings
from p1_control_server.heartbeat import HeartbeatSender
from p1_control_server.ring_buffer import RingBuffer
from p1_control_server.serial_link import SerialLink
from p1_control_server.telemetry_broadcaster import WsManager
from shared.cf_access import CfAccessError, CfAccessVerifier
from shared.logging_setup import get_logger

log = get_logger(__name__)

# Type alias for the serial-write callback we receive from main.
SendLineFn = Callable[[str], None]


def build_router(
    *,
    settings: Settings,
    verifier: CfAccessVerifier,
    validator: CommandValidator,
    serial_link: SerialLink,
    ring: RingBuffer,
    ws_manager: WsManager,
    heartbeat: HeartbeatSender,
) -> APIRouter:
    router = APIRouter()

    @router.websocket("/control/ws")
    async def control_ws(ws: WebSocket) -> None:
        # -----------------------------------------------------------------
        # 1. Auth handshake BEFORE accept()
        # -----------------------------------------------------------------
        token = ws.headers.get("cf-access-jwt-assertion")
        if not token:
            # Local/dev bypass: if cloudflared is not in front (direct localhost),
            # allow connections from loopback only.
            client_host = ws.client.host if ws.client else ""
            if client_host not in ("127.0.0.1", "::1"):
                await ws.close(code=status.WS_1008_POLICY_VIOLATION)
                log.info("ws_rejected_no_jwt", client=client_host)
                return
            operator_id = "local-dev"
        else:
            try:
                identity = verifier.verify(token)
                operator_id = identity.email
            except CfAccessError as e:
                await ws.close(code=status.WS_1008_POLICY_VIOLATION)
                log.info("ws_rejected_bad_jwt", err=str(e))
                return

        await ws.accept()
        await ws_manager.add(ws)
        log.info("ws_connected", operator=operator_id, clients=ws_manager.count)

        rate_state = MotorRateState(rate_hz=settings.motor_rate_per_sec)

        try:
            while True:
                raw = await ws.receive_json()
                result = validator.parse(raw)

                # ----- Rejection branch -----
                if isinstance(result, Rejected):
                    await ws.send_json({
                        "type": "command_rejected",
                        "reason": result.reason,
                        "detail": result.detail,
                        "original": raw,
                    })
                    continue

                # ----- Typed command branches -----
                if isinstance(result, MotorCommand):
                    await _handle_motor(
                        cmd=result,
                        ws=ws,
                        rate_state=rate_state,
                        validator=validator,
                        serial_link=serial_link,
                        heartbeat=heartbeat,
                        operator_id=operator_id,
                    )
                elif isinstance(result, ServoCommand):
                    line = validator.translate_servo(result)
                    serial_link.write_line(line)
                    heartbeat.note_activity()
                elif isinstance(result, HeartbeatCommand):
                    # Pure keep-alive from browser. Forwarded to Arduino too.
                    serial_link.write_line(validator.translate_heartbeat())
                    heartbeat.note_activity()
                elif isinstance(result, EstopCommand):
                    serial_link.write_line(validator.translate_estop())
                    heartbeat.note_activity()
                    log.warning("estop_triggered", operator=operator_id)
                elif isinstance(result, ResumeFromCommand):
                    snapshots = ring.slice_since(result.ts)
                    await ws.send_json({
                        "type": "buffered_telemetry",
                        "snapshots": snapshots,
                        "gap_start": result.ts if snapshots else None,
                        "gap_end": snapshots[-1]["server_ts"] if snapshots else None,
                    })
                else:
                    # ack_alert or any future type — no-op for now
                    pass

        except WebSocketDisconnect:
            log.info("ws_disconnected", operator=operator_id)
        except Exception as e:
            log.exception("ws_error", err=str(e), operator=operator_id)
        finally:
            await ws_manager.remove(ws)

    return router


async def _handle_motor(
    *,
    cmd: MotorCommand,
    ws: WebSocket,
    rate_state: MotorRateState,
    validator: CommandValidator,
    serial_link: SerialLink,
    heartbeat: HeartbeatSender,
    operator_id: str,
) -> None:
    # Rate limit / coalesce
    if not rate_state.accept(cmd.direction, cmd.speed):
        # Silent drop — don't spam rejections for expected rate-limiting.
        return

    # Safety gate
    rejection = validator.safety_gate(cmd)
    if rejection is not None:
        await ws.send_json({
            "type": "command_rejected",
            "reason": rejection.reason,
            "detail": rejection.detail,
            "original": cmd.model_dump(),
        })
        log.info(
            "motor_rejected",
            reason=rejection.reason,
            operator=operator_id,
            direction=cmd.direction,
            speed=cmd.speed,
        )
        # If it was an obstacle while moving forward, force a STOP to Arduino
        # so the operator's continuous forward keypresses don't keep driving
        # into the obstacle if they lift the key.
        if rejection.reason == "obstacle":
            serial_link.write_line("MS")
        return

    # Translate + send
    line = validator.translate_motor(cmd)
    serial_link.write_line(line)
    heartbeat.note_activity()
