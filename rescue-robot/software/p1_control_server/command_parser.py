"""
Command validation and translation.

Every incoming WebSocket command goes through this pipeline:

    1. Schema validation  (Pydantic — rejects junk early)
    2. Rate limiting      (20 Hz max per connection)
    3. Coalescing         (drop duplicates within 50 ms)
    4. Safety gate        (obstacle, armed state)
    5. Translation        (JSON -> Arduino ASCII line)

Steps 1–4 may reject; step 5 always succeeds if we got there. Rejections
return a structured `command_rejected` message to the browser.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Literal, Optional

from pydantic import BaseModel, Field, ValidationError

from p1_control_server.shared_state import SharedState
from shared.logging_setup import get_logger

log = get_logger(__name__)


# ---------------------------------------------------------------------------
# Inbound schemas
# ---------------------------------------------------------------------------
class MotorCommand(BaseModel):
    type: Literal["motor"]
    direction: Literal["forward", "backward", "left", "right", "stop"]
    speed: int = Field(ge=0, le=255)
    ts: float | None = None


class ServoCommand(BaseModel):
    type: Literal["servo"]
    pan: int = Field(ge=0, le=180)
    tilt: int = Field(ge=0, le=180)
    ts: float | None = None


class HeartbeatCommand(BaseModel):
    type: Literal["heartbeat"]
    ts: float | None = None


class ResumeFromCommand(BaseModel):
    type: Literal["resume_from"]
    ts: float


class EstopCommand(BaseModel):
    type: Literal["estop"]
    ts: float | None = None


class AckAlertCommand(BaseModel):
    type: Literal["ack_alert"]
    alert_id: str


# ---------------------------------------------------------------------------
# Rejection
# ---------------------------------------------------------------------------
@dataclass
class Rejected:
    reason: Literal["grammar", "rate_limit", "obstacle", "disarmed", "unknown"]
    detail: dict | None = None


# ---------------------------------------------------------------------------
# Per-connection rate limiter + coalescer
# ---------------------------------------------------------------------------
class MotorRateState:
    """
    Track the last motor send per WS connection.

    - Rate limit: max 1 send per 1000/motor_rate_hz ms (=50 ms @ 20 Hz)
    - Coalesce  : drop if (direction,speed) equals last send within 50 ms
    """

    __slots__ = ("_last_send_ts", "_last_direction", "_last_speed", "_min_interval_s")

    def __init__(self, rate_hz: int = 20):
        self._last_send_ts: float = 0.0
        self._last_direction: str = ""
        self._last_speed: int = -1
        self._min_interval_s: float = 1.0 / max(1, rate_hz)

    def accept(self, direction: str, speed: int) -> bool:
        now = time.monotonic()
        dt = now - self._last_send_ts
        # Stop commands always pass (safety)
        if direction == "stop":
            self._last_send_ts = now
            self._last_direction = direction
            self._last_speed = speed
            return True
        # Coalesce exact duplicates inside min interval
        if (
            direction == self._last_direction
            and speed == self._last_speed
            and dt < self._min_interval_s
        ):
            return False
        if dt < self._min_interval_s:
            return False
        self._last_send_ts = now
        self._last_direction = direction
        self._last_speed = speed
        return True


# ---------------------------------------------------------------------------
# Main validator
# ---------------------------------------------------------------------------
class CommandValidator:
    """
    Stateless with respect to per-connection rate (caller supplies MotorRateState).
    Reads SharedState to check obstacle + armed.
    """

    def __init__(self, state: SharedState, min_safe_cm: int):
        self._state = state
        self._min_safe_cm = min_safe_cm

    def parse(self, raw: dict) -> BaseModel | Rejected:
        """Return a typed command model, or Rejected('grammar')."""
        t = raw.get("type")
        try:
            if t == "motor":
                return MotorCommand.model_validate(raw)
            if t == "servo":
                return ServoCommand.model_validate(raw)
            if t == "heartbeat":
                return HeartbeatCommand.model_validate(raw)
            if t == "resume_from":
                return ResumeFromCommand.model_validate(raw)
            if t == "estop":
                return EstopCommand.model_validate(raw)
            if t == "ack_alert":
                return AckAlertCommand.model_validate(raw)
        except ValidationError as e:
            return Rejected("grammar", detail={"errors": e.errors()})
        return Rejected("unknown", detail={"type": t})

    def safety_gate(self, cmd: MotorCommand) -> Optional[Rejected]:
        """Return Rejected if command is unsafe given current state; else None."""
        if cmd.direction == "stop":
            return None      # stop always allowed
        snap = self._state.snapshot()
        if cmd.direction == "forward" and snap["distance_cm"] < self._min_safe_cm:
            return Rejected(
                "obstacle",
                detail={"distance_cm": snap["distance_cm"], "min_safe_cm": self._min_safe_cm},
            )
        if snap["armed"] == 0 and cmd.direction != "stop":
            return Rejected("disarmed", detail={"armed": 0})
        return None

    # ----- Translation to Arduino wire format -----
    @staticmethod
    def translate_motor(cmd: MotorCommand) -> str:
        d = {
            "forward": "F",
            "backward": "B",
            "left": "L",
            "right": "R",
            "stop": "S",
        }[cmd.direction]
        if cmd.direction == "stop":
            return "MS"
        return f"M{d}{cmd.speed}"

    @staticmethod
    def translate_servo(cmd: ServoCommand) -> str:
        return f"V{cmd.pan},{cmd.tilt}"

    @staticmethod
    def translate_heartbeat() -> str:
        return "H"

    @staticmethod
    def translate_estop() -> str:
        return "X"
