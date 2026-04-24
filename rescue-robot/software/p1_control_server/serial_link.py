"""
SerialLink — ownership of /dev/ttyACM0.

Design notes
------------
1. Arduino UNO R3 exposes a CDC ACM device via its ATmega16U2. The device node
   on Linux is /dev/ttyACM0 (NOT /dev/ttyUSB0 — that's FTDI/CP2102 boards).

2. Every time Linux opens the CDC device, DTR is asserted, which resets the
   Arduino via the bootloader's reset circuit. We suppress this with
   pyserial's dsrdtr=False. The first-ever open after USB enumeration still
   resets once; we wait for the "READY" banner before proceeding.

3. We hold the port exclusively with two belts:
     - pyserial's exclusive=True (maps to POSIX O_EXCL)
     - fcntl.flock(LOCK_EX | LOCK_NB)
   Either alone is sufficient; having both means a misbehaving second process
   sees EBUSY and exits cleanly instead of corrupting the stream.

4. We use a thread (not asyncio) for blocking serial reads because
   asyncio-serial libraries are less portable than pyserial and a single
   dedicated thread is trivially correct. The thread forwards lines to the
   asyncio loop via loop.call_soon_threadsafe().
"""
from __future__ import annotations

import asyncio
import fcntl
import threading
import time
from typing import Callable

import serial

from shared.logging_setup import get_logger

log = get_logger(__name__)


class SerialLinkError(Exception):
    pass


class SerialLink:
    """
    Bidirectional Arduino link. Owns /dev/ttyACM0 exclusively for its lifetime.

    Public API:
        await link.open()                            # blocking handshake, do once
        link.write_line("MF180")                      # appends "\n"
        link.start_reader(loop, on_line)              # launches reader thread
        link.last_line_age_ms  (property)             # for /healthz
        await link.close()
    """

    def __init__(self, port: str, baud: int = 115200, handshake_timeout_s: float = 5.0):
        self._port_name = port
        self._baud = baud
        self._ser: serial.Serial | None = None
        self._reader_thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._handshake_timeout_s = handshake_timeout_s
        self._last_line_ts = 0.0
        self._lock = threading.Lock()
        self._write_lock = threading.Lock()  # serial.write is not thread-safe

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    async def open(self) -> None:
        """
        Open the port, suppress DTR reset, verify Arduino is alive.

        Raises SerialLinkError on any failure; caller should exit with
        non-zero code so P3 can decide to respawn.
        """
        log.info("serial_opening", port=self._port_name, baud=self._baud)

        def _open_blocking() -> serial.Serial:
            # dsrdtr=False: do NOT toggle DTR on open. Without this, Arduino
            # resets every time pyserial opens the port — which is every
            # process restart.
            s = serial.Serial(
                port=self._port_name,
                baudrate=self._baud,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                timeout=1.0,            # read timeout (s)
                write_timeout=1.0,
                dsrdtr=False,
                rtscts=False,
                exclusive=True,         # O_EXCL
            )
            # Belt 2: flock on the underlying fd
            fcntl.flock(s.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return s

        try:
            self._ser = await asyncio.get_event_loop().run_in_executor(None, _open_blocking)
        except (serial.SerialException, OSError, BlockingIOError) as e:
            log.error("serial_open_failed", err=str(e))
            raise SerialLinkError(f"open failed: {e}") from e

        # After first open, Arduino auto-resets via initial DTR pulse on enumeration
        # (can't avoid that one). Wait for READY banner.
        try:
            await self._wait_for_ready()
        except SerialLinkError:
            # Might be a warm boot (P1 was killed, reopened without reset).
            # Send "?\n" and see if we get a telemetry line back.
            log.info("ready_banner_missed_trying_status_query")
            self.write_line("?")
            ok = await self._wait_for_any_line(timeout_s=2.0)
            if not ok:
                await self.close()
                raise SerialLinkError("arduino handshake failed (no READY and no response to ?)")

        log.info("serial_ready")

    async def _wait_for_ready(self) -> None:
        """Wait up to handshake_timeout_s for 'READY' line from Arduino."""
        deadline = time.monotonic() + self._handshake_timeout_s
        assert self._ser is not None
        loop = asyncio.get_event_loop()
        while time.monotonic() < deadline:
            line = await loop.run_in_executor(None, self._read_line_blocking)
            if line is None:
                continue
            if "READY" in line:
                return
        raise SerialLinkError("no READY banner")

    async def _wait_for_any_line(self, timeout_s: float) -> bool:
        deadline = time.monotonic() + timeout_s
        loop = asyncio.get_event_loop()
        while time.monotonic() < deadline:
            line = await loop.run_in_executor(None, self._read_line_blocking)
            if line:
                return True
        return False

    def _read_line_blocking(self) -> str | None:
        assert self._ser is not None
        try:
            raw = self._ser.readline()
        except serial.SerialException as e:
            log.warning("serial_read_exception", err=str(e))
            return None
        if not raw:
            return None
        try:
            return raw.decode("ascii", errors="replace").strip()
        except UnicodeDecodeError:
            return None

    async def close(self) -> None:
        self._stop.set()
        if self._reader_thread and self._reader_thread.is_alive():
            self._reader_thread.join(timeout=2.0)
        if self._ser and self._ser.is_open:
            self._ser.close()
        log.info("serial_closed")

    # ------------------------------------------------------------------
    # Writing
    # ------------------------------------------------------------------
    def write_line(self, line: str) -> None:
        """Non-blocking write. Appends '\\n'. Safe from any thread."""
        if self._ser is None or not self._ser.is_open:
            return
        data = (line + "\n").encode("ascii", errors="replace")
        try:
            with self._write_lock:
                self._ser.write(data)
        except serial.SerialTimeoutException:
            log.warning("serial_write_timeout", line=line[:20])
        except serial.SerialException as e:
            log.error("serial_write_failed", err=str(e))

    # ------------------------------------------------------------------
    # Reading (background thread)
    # ------------------------------------------------------------------
    def start_reader(
        self,
        loop: asyncio.AbstractEventLoop,
        on_line: Callable[[str], None],
    ) -> None:
        """
        Launch a background thread that reads lines forever and dispatches
        each complete line to on_line via loop.call_soon_threadsafe.

        on_line must be cheap; it runs on the asyncio loop thread.
        """
        def _run() -> None:
            log.info("serial_reader_started")
            while not self._stop.is_set():
                line = self._read_line_blocking()
                if line is None:
                    continue
                with self._lock:
                    self._last_line_ts = time.time()
                loop.call_soon_threadsafe(on_line, line)
            log.info("serial_reader_stopped")

        t = threading.Thread(target=_run, name="serial-reader", daemon=True)
        t.start()
        self._reader_thread = t

    # ------------------------------------------------------------------
    # Health
    # ------------------------------------------------------------------
    @property
    def is_connected(self) -> bool:
        return self._ser is not None and self._ser.is_open

    @property
    def last_line_age_ms(self) -> int:
        with self._lock:
            if self._last_line_ts == 0.0:
                return 10_000_000
            return int((time.time() - self._last_line_ts) * 1000)
