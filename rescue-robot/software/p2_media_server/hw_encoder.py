"""
Hardware H.264 encoder for aiortc on Raspberry Pi.

aiortc's default H.264 encoder is libx264 (software). On a Pi 4 that uses
30-50% CPU for 480p/10fps, which leaves no headroom for the rest of P2 and
heats up the Pi.

The Pi has a hardware H.264 encoder exposed as /dev/video11 via the
bcm2835-codec driver, accessible through FFmpeg as the "h264_v4l2m2m" codec.
aiortc doesn't know about it. We monkey-patch aiortc's internal H264Encoder
to wrap that FFmpeg codec instead of libx264.

If the hardware encoder fails to initialise (driver missing, dev environment,
etc.) we log a warning and fall back to libx264.

This patch MUST be applied BEFORE any RTCPeerConnection is constructed —
aiortc selects the encoder class at peer-connection creation time.
"""
from __future__ import annotations

from fractions import Fraction
from typing import Iterator

import av
from aiortc.codecs import h264 as h264mod
from aiortc.jitterbuffer import JitterFrame

from shared.logging_setup import get_logger

log = get_logger(__name__)


def _probe_hw_encoder() -> bool:
    """Try to open an h264_v4l2m2m encoder. Return True if it works."""
    try:
        codec = av.CodecContext.create("h264_v4l2m2m", "w")
        codec.width = 640
        codec.height = 480
        codec.pix_fmt = "yuv420p"
        codec.time_base = Fraction(1, 30)
        codec.bit_rate = 500_000
        codec.open()
        codec.close()
        return True
    except Exception as e:
        log.warning("hw_h264_probe_failed", err=str(e))
        return False


def install_hw_h264_encoder(settings) -> str:
    """
    Install the hardware H.264 encoder if requested and available.

    Returns the encoder name that was actually installed ("h264_v4l2m2m" or
    "libx264").
    """
    if settings.encoder_mode != "hw":
        log.info("encoder_mode_sw_forced")
        return "libx264"

    if not _probe_hw_encoder():
        log.warning("hw_h264_unavailable_falling_back_to_libx264")
        return "libx264"

    # Build the patched encoder class. We subclass aiortc's H264Encoder and
    # override _create_codec() — the one seam aiortc gives us.
    #
    # aiortc's H264Encoder has an internal lazy-init pattern; we match it.
    original_cls = h264mod.H264Encoder

    class HwH264Encoder(original_cls):  # type: ignore[misc]
        def _create_codec(self, codec_name: str, bitrate: int, width: int, height: int):
            # aiortc passes codec_name="libx264" — we ignore it and use hw.
            codec = av.CodecContext.create("h264_v4l2m2m", "w")
            codec.width = width
            codec.height = height
            codec.pix_fmt = "yuv420p"
            codec.time_base = Fraction(1, settings.video_fps)
            codec.framerate = Fraction(settings.video_fps, 1)
            codec.bit_rate = settings.video_bitrate
            codec.bit_rate_tolerance = settings.video_bitrate // 4
            codec.gop_size = settings.video_fps * 3   # I-frame every 3 s
            codec.open()
            return codec

    h264mod.H264Encoder = HwH264Encoder  # type: ignore[misc]
    log.info("hw_h264_installed", device="/dev/video11")
    return "h264_v4l2m2m"
