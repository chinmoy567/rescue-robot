"""
GPS reader — dedicated thread reading NMEA from /dev/serial0.

The UART is slow (9600 baud default for NEO-6M) and pynmea2 parses one line at
a time, so a thread works fine. We push results directly into SharedState
which has its own lock.

Setup on the Pi (one-time):
    sudo raspi-config nonint do_serial_cons 1          # disable console
    sudo raspi-config nonint do_serial_hw 0            # enable hw UART
    echo 'enable_uart=1' | sudo tee -a /boot/firmware/config.txt
    sudo systemctl disable serial-getty@ttyAMA0.service
    # reboot
"""
from __future__ import annotations

import threading
import time

import pynmea2
import serial

from p1_control_server.shared_state import SharedState
from shared.logging_setup import get_logger

log = get_logger(__name__)


class GpsReader:
    def __init__(self, device: str, baud: int, state: SharedState):
        self._device = device
        self._baud = baud
        self._state = state
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    def start(self) -> None:
        t = threading.Thread(target=self._run, name="gps-reader", daemon=True)
        t.start()
        self._thread = t
        log.info("gps_reader_started", device=self._device, baud=self._baud)

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2.0)

    def _run(self) -> None:
        # Retry loop — if the UART isn't ready (e.g. Pi config not done), keep trying.
        ser: serial.Serial | None = None
        while not self._stop.is_set():
            if ser is None:
                try:
                    ser = serial.Serial(self._device, baudrate=self._baud, timeout=1.0)
                    log.info("gps_serial_opened")
                except (serial.SerialException, FileNotFoundError) as e:
                    log.warning("gps_open_failed_will_retry", err=str(e))
                    time.sleep(5.0)
                    continue

            try:
                raw = ser.readline()
            except serial.SerialException as e:
                log.warning("gps_read_exception", err=str(e))
                try:
                    ser.close()
                except Exception:
                    pass
                ser = None
                continue

            if not raw:
                continue

            try:
                line = raw.decode("ascii", errors="replace").strip()
            except UnicodeDecodeError:
                continue

            if not line.startswith("$"):
                continue

            # We parse two sentence types:
            #   GPGGA / GNGGA : fix data (quality, satellites)
            #   GPRMC / GNRMC : minimum recommended (lat/lon/speed)
            # GGA gives us sats + fix quality; RMC gives lat/lon consistently.
            head = line[1:6]
            if head not in ("GPGGA", "GNGGA", "GPRMC", "GNRMC"):
                continue

            try:
                msg = pynmea2.parse(line)
            except pynmea2.ParseError:
                continue

            if head.endswith("GGA"):
                # Only update satellite/fix-quality on GGA
                try:
                    fix = int(msg.gps_qual or 0)
                    sats = int(msg.num_sats or 0)
                except (AttributeError, ValueError, TypeError):
                    continue
                # Preserve existing lat/lon if this line's position is missing
                lat = getattr(msg, "latitude", None)
                lon = getattr(msg, "longitude", None)
                if lat is not None and lon is not None and fix > 0:
                    self._state.set_gps(float(lat), float(lon), fix, sats)
                # If we have a fix but no lat/lon yet (rare), still update fix
            elif head.endswith("RMC"):
                status = getattr(msg, "status", "V")
                if status != "A":  # A = active (valid), V = void (no fix)
                    continue
                try:
                    lat = float(msg.latitude)
                    lon = float(msg.longitude)
                except (AttributeError, ValueError, TypeError):
                    continue
                # RMC doesn't carry fix quality; keep whatever GGA set, default 1
                with self._state._lock:
                    prev_fix = self._state.gps_fix
                    prev_sats = self._state.gps_sats
                self._state.set_gps(lat, lon, max(prev_fix, 1), prev_sats)
