"""
Speaker sink for inbound operator audio.

When the browser sends audio through WebRTC, P2 receives it as a
MediaStreamTrack. We route that track into MediaRecorder with format="alsa"
which writes to the USB speaker.

One recorder per peer connection (per operator). Started when the 'track'
event arrives with kind=="audio", stopped when the PC closes.
"""
from __future__ import annotations

from aiortc.contrib.media import MediaRecorder
from aiortc.mediastreams import MediaStreamTrack

from p2_media_server.config import Settings
from shared.logging_setup import get_logger

log = get_logger(__name__)


class SpeakerSink:
    """Wraps a MediaRecorder targeting the ALSA speaker device."""

    def __init__(self, settings: Settings):
        self._settings = settings
        self._recorder: MediaRecorder | None = None
        self._started = False

    async def attach_track(self, track: MediaStreamTrack) -> None:
        if track.kind != "audio":
            return
        try:
            self._recorder = MediaRecorder(
                self._settings.audio_alsa_device,
                format="alsa",
            )
            self._recorder.addTrack(track)
            await self._recorder.start()
            self._started = True
            log.info("speaker_started", device=self._settings.audio_alsa_device)
        except Exception as e:
            log.error("speaker_start_failed", err=str(e))
            self._recorder = None

    async def stop(self) -> None:
        if self._recorder and self._started:
            try:
                await self._recorder.stop()
            except Exception as e:
                log.warning("speaker_stop_exception", err=str(e))
        self._recorder = None
        self._started = False
