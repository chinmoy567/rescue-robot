"""P2 configuration. Mirrors P1 pattern; only TURN + media-specific keys."""
from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file="/etc/rescue-robot/.env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- Server binding (localhost only; cloudflared proxies) ---
    p2_host: str = "127.0.0.1"
    p2_port: int = 8002
    victim_display_host: str = "127.0.0.1"
    victim_display_port: int = 8088

    # --- Cloudflare Access ---
    cf_access_team: str = Field(...)
    cf_access_aud: str = Field(...)

    # --- TURN (P2 has its OWN copy of creds for its own PC) ---
    turn_static_auth_secret: str = Field(...)
    turn_primary_urls: str = Field(...)
    turn_backup_urls: str = ""
    turn_ttl_seconds: int = 28800

    # --- Media devices ---
    camera_device: str = "/dev/video0"
    audio_alsa_device: str = "hw:1,0"   # run `arecord -l` to find

    # --- Video params ---
    video_width: int = 640
    video_height: int = 480
    video_fps: int = 10
    video_bitrate: int = 500_000
    video_input_format: str = "mjpeg"   # C270 supports mjpeg natively at 10fps

    # --- Audio params ---
    audio_bitrate: int = 32_000
    audio_sample_rate: int = 48000
    audio_channels: int = 1

    # --- Encoder preference ---
    # "hw" = try h264_v4l2m2m first, fall back to libx264 on failure
    # "sw" = force libx264 (useful for dev on non-Pi hardware)
    encoder_mode: str = "hw"

    log_level: str = "INFO"


def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
