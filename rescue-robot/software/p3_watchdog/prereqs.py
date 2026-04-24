"""
Prerequisite checker — run at startup before spawning P1/P2.

If /dev/ttyACM0 (Arduino) or /dev/video0 (camera) isn't yet enumerated, we
wait up to 60 s for them to appear. Missing devices after the grace period
don't stop us from starting — P1/P2 will exit 4 with a clear log, and P3
will retry on a slower cadence.

This avoids the classic "race between udev and systemd" where our service
starts before the USB devices have been populated.
"""
from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass

from p3_watchdog.config import Settings
from shared.logging_setup import get_logger

log = get_logger(__name__)


@dataclass
class PrereqStatus:
    arduino_present: bool
    gps_present: bool
    camera_present: bool

    @property
    def all_present(self) -> bool:
        return self.arduino_present and self.camera_present
        # GPS is optional — robot can operate without GPS fix


async def wait_for_prereqs(settings: Settings, timeout_s: float = 60.0) -> PrereqStatus:
    deadline = asyncio.get_event_loop().time() + timeout_s

    while True:
        status = PrereqStatus(
            arduino_present=os.path.exists(settings.arduino_device),
            gps_present=os.path.exists(settings.gps_device),
            camera_present=os.path.exists(settings.camera_device),
        )

        if status.all_present:
            log.info(
                "prereqs_ready",
                arduino=settings.arduino_device,
                gps=settings.gps_device,
                camera=settings.camera_device,
            )
            return status

        missing = []
        if not status.arduino_present:
            missing.append(settings.arduino_device)
        if not status.camera_present:
            missing.append(settings.camera_device)

        now = asyncio.get_event_loop().time()
        if now >= deadline:
            log.warning("prereqs_timeout", missing=missing)
            return status

        log.info("waiting_for_prereqs", missing=missing)
        await asyncio.sleep(2.0)
