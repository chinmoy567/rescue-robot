"""
Shared in-memory state for P1.

The state is written by three sources:
  1. SerialLink background task (Arduino telemetry)       — asyncio
  2. GpsReader thread (GPS fixes)                          — threading
  3. TurnStatusReader (reads P3's status file)             — asyncio

It is read by:
  - TelemetryBroadcaster (to build outbound JSON)
  - CommandValidator (to check distance_cm before forwarding)
  - /healthz (to report last_telem_age_ms)

A single threading.Lock guards all writes. Readers take a snapshot() which
returns a shallow dict copy; no lock held during WebSocket send.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class SharedState:
    # ----- Arduino telemetry -----
    fw_state: int = 0
    armed: int = 0
    motor_left_dir: int = 0
    motor_left_pwm: int = 0
    motor_right_dir: int = 0
    motor_right_pwm: int = 0
    pan_deg: int = 90
    tilt_deg: int = 90
    distance_cm: int = 400
    pir: int = 0
    temperature_c: float = 0.0
    humidity_pct: int = 0
    gas_raw: int = 0
    ir_left: int = 0
    ir_right: int = 0
    arduino_millis: int = 0
    last_telem_ts: float = 0.0           # wall clock, seconds

    # ----- GPS -----
    lat: float | None = None
    lon: float | None = None
    gps_fix: int = 0
    gps_sats: int = 0
    last_gps_ts: float = 0.0

    # ----- TURN status (from P3 via /run file) -----
    turn_primary_reachable: bool = False
    turn_backup_reachable: bool = False
    turn_endpoint_in_use: str = "none"
    turn_last_check_ts: float = 0.0

    # ----- WS connections -----
    clients_connected: int = 0

    _lock: threading.Lock = field(default_factory=threading.Lock)

    # ----- Writers -----

    def set_from_telemetry_fields(self, fields: list[str]) -> bool:
        """
        Ingest a parsed telemetry line (16 fields). Returns True on success.

        Field order matches Arduino firmware rescue_robot.ino send_telem().
        """
        if len(fields) != 16:
            return False
        try:
            with self._lock:
                self.fw_state        = int(fields[0])
                self.motor_left_dir  = int(fields[1])
                self.motor_left_pwm  = int(fields[2])
                self.motor_right_dir = int(fields[3])
                self.motor_right_pwm = int(fields[4])
                self.pan_deg         = int(fields[5])
                self.tilt_deg        = int(fields[6])
                self.armed           = int(fields[7])
                self.distance_cm     = int(fields[8])
                self.pir             = int(fields[9])
                self.temperature_c   = int(fields[10]) / 10.0
                self.humidity_pct    = int(fields[11])
                self.gas_raw         = int(fields[12])
                self.ir_left         = int(fields[13])
                self.ir_right        = int(fields[14])
                self.arduino_millis  = int(fields[15])
                self.last_telem_ts   = time.time()
            return True
        except (ValueError, IndexError):
            return False

    def set_gps(self, lat: float, lon: float, fix: int, sats: int) -> None:
        with self._lock:
            self.lat = lat
            self.lon = lon
            self.gps_fix = fix
            self.gps_sats = sats
            self.last_gps_ts = time.time()

    def set_turn_status(
        self,
        primary: bool,
        backup: bool,
        endpoint: str,
        check_ts: float,
    ) -> None:
        with self._lock:
            self.turn_primary_reachable = primary
            self.turn_backup_reachable = backup
            self.turn_endpoint_in_use = endpoint
            self.turn_last_check_ts = check_ts

    def set_clients_connected(self, n: int) -> None:
        with self._lock:
            self.clients_connected = n

    # ----- Readers -----

    @property
    def last_telem_age_ms(self) -> int:
        if self.last_telem_ts == 0.0:
            return 10_000_000  # huge sentinel — "never"
        return int((time.time() - self.last_telem_ts) * 1000)

    def snapshot(self) -> dict[str, Any]:
        """Atomic shallow copy, safe to broadcast."""
        with self._lock:
            return {
                "fw_state": self.fw_state,
                "armed": self.armed,
                "motor_left_dir": self.motor_left_dir,
                "motor_left_pwm": self.motor_left_pwm,
                "motor_right_dir": self.motor_right_dir,
                "motor_right_pwm": self.motor_right_pwm,
                "pan_deg": self.pan_deg,
                "tilt_deg": self.tilt_deg,
                "distance_cm": self.distance_cm,
                "pir": self.pir,
                "temperature_c": self.temperature_c,
                "humidity_pct": self.humidity_pct,
                "gas_raw": self.gas_raw,
                "ir_left": self.ir_left,
                "ir_right": self.ir_right,
                "arduino_millis": self.arduino_millis,
                "lat": self.lat,
                "lon": self.lon,
                "gps_fix": self.gps_fix,
                "gps_sats": self.gps_sats,
                "turn_primary_reachable": self.turn_primary_reachable,
                "turn_backup_reachable": self.turn_backup_reachable,
                "turn_endpoint_in_use": self.turn_endpoint_in_use,
                "clients_connected": self.clients_connected,
            }
