"""
Media source factories for camera and microphone.

We use aiortc.contrib.media.MediaPlayer which wraps FFmpeg. This gives us
a proven code path for V4L2 capture + ALSA audio without reinventing it.

The camera is opened at low resolution and framerate on purpose:
  - 640×480 @ 10 fps @ 500 kbps  => ~240 MB/h of TURN bandwidth.
  - Within Metered.ca free tier (50 GB / month).
  - Fits comfortably in 4G uplink even in weak-signal areas.

We also keep a MediaRelay so multiple consumers (operator + victim display)
can share one capture instance instead of opening the camera twice.
"""
from __future__ import annotations

from aiortc.contrib.media import MediaPlayer, MediaRelay
from aiortc.mediastreams import AudioStreamTrack, VideoStreamTrack

from p2_media_server.config import Settings
from shared.logging_setup import get_logger

log = get_logger(__name__)


class MediaSources:
    """
    Owns the camera + microphone capture. One-per-process.

    Usage:
        sources = MediaSources(settings)
        sources.open()
        video_track = sources.relay_video()
        audio_track = sources.relay_audio()
    """

    def __init__(self, settings: Settings):
        self._settings = settings
        self._camera: MediaPlayer | None = None
        self._mic: MediaPlayer | None = None
        self._relay = MediaRelay()

    def open(self) -> None:
        s = self._settings

        # --- Camera ---
        # V4L2 capture with input format hint. MJPEG is the sweet spot on the
        # Logitech C270: the camera does MJPEG at 10 fps with ~5% USB bandwidth,
        # FFmpeg decodes to raw, aiortc re-encodes to H.264.
        try:
            self._camera = MediaPlayer(
                s.camera_device,
                format="v4l2",
                options={
                    "video_size": f"{s.video_width}x{s.video_height}",
                    "framerate": str(s.video_fps),
                    "input_format": s.video_input_format,
                },
            )
            log.info(
                "camera_opened",
                device=s.camera_device,
                size=f"{s.video_width}x{s.video_height}",
                fps=s.video_fps,
            )
        except Exception as e:
            log.error("camera_open_failed", err=str(e))
            self._camera = None

        # --- Microphone ---
        try:
            self._mic = MediaPlayer(
                s.audio_alsa_device,
                format="alsa",
                options={
                    "channels": str(s.audio_channels),
                    "sample_rate": str(s.audio_sample_rate),
                },
            )
            log.info("mic_opened", device=s.audio_alsa_device)
        except Exception as e:
            log.error("mic_open_failed", err=str(e))
            self._mic = None

    def relay_video(self) -> VideoStreamTrack | None:
        if not self._camera or not self._camera.video:
            return None
        return self._relay.subscribe(self._camera.video)

    def relay_audio(self) -> AudioStreamTrack | None:
        if not self._mic or not self._mic.audio:
            return None
        return self._relay.subscribe(self._mic.audio)

    @property
    def camera_opened(self) -> bool:
        return self._camera is not None and self._camera.video is not None

    @property
    def mic_opened(self) -> bool:
        return self._mic is not None and self._mic.audio is not None
