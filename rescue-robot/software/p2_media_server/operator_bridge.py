"""
Bridge between the operator peer connection and the victim peer connection.

When the operator's PC receives their camera+mic tracks (inbound to the
robot), we store references to those MediaStreamTracks here. The victim
display's PC then adds those same tracks to its outbound set so the trapped
person sees the operator's face and hears their voice on the 7" LCD.

This is deliberately a tiny module — it's a pure data holder. Concurrency
is handled by asyncio.Lock because the victim connection can arrive before
or after the operator's tracks are ready.
"""
from __future__ import annotations

import asyncio

from aiortc.mediastreams import MediaStreamTrack

from shared.logging_setup import get_logger

log = get_logger(__name__)


class OperatorTracksBridge:
    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._video: MediaStreamTrack | None = None
        self._audio: MediaStreamTrack | None = None
        self._waiters: list[asyncio.Future] = []

    async def set_video(self, track: MediaStreamTrack) -> None:
        async with self._lock:
            self._video = track
            self._notify_waiters_locked()
        log.info("operator_video_registered")

    async def set_audio(self, track: MediaStreamTrack) -> None:
        async with self._lock:
            self._audio = track
            self._notify_waiters_locked()
        log.info("operator_audio_registered")

    async def clear(self) -> None:
        async with self._lock:
            self._video = None
            self._audio = None

    def _notify_waiters_locked(self) -> None:
        for fut in self._waiters:
            if not fut.done():
                fut.set_result(True)
        self._waiters.clear()

    async def wait_for_tracks(self, timeout_s: float = 15.0) -> bool:
        """Block until at least one track is registered or timeout."""
        async with self._lock:
            if self._video is not None or self._audio is not None:
                return True
            fut: asyncio.Future = asyncio.get_event_loop().create_future()
            self._waiters.append(fut)
        try:
            await asyncio.wait_for(fut, timeout=timeout_s)
            return True
        except asyncio.TimeoutError:
            return False

    @property
    def video(self) -> MediaStreamTrack | None:
        return self._video

    @property
    def audio(self) -> MediaStreamTrack | None:
        return self._audio
