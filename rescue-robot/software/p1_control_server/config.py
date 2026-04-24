"""
P1 configuration — loaded from environment variables (via /etc/rescue-robot/.env
when launched by P3).

Using pydantic-settings gives us:
  - Type validation at startup (failures are loud, not latent)
  - Explicit documentation of every knob
  - Easy overriding for tests
"""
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

    # --- Serial to Arduino ---
    arduino_device: str = "/dev/ttyACM0"
    arduino_baud: int = 115200

    # --- GPS on Pi UART ---
    gps_device: str = "/dev/serial0"
    gps_baud: int = 9600

    # --- HTTP server binding ---
    p1_host: str = "127.0.0.1"
    p1_port: int = 8001

    # --- Cloudflare Access ---
    cf_access_team: str = Field(..., description="e.g. my-team (without .cloudflareaccess.com)")
    cf_access_aud: str = Field(..., description="Application AUD tag")

    # --- TURN (issued to browser via /api/ice-config) ---
    turn_static_auth_secret: str = Field(..., description="32+ char random; matches coturn")
    turn_primary_urls: str = Field(
        ...,
        description="Comma-separated TURN URLs, e.g. turn:host:3478?transport=udp,turn:host:443?transport=tcp",
    )
    turn_backup_urls: str = ""
    turn_ttl_seconds: int = 28800

    # --- Heartbeat & timing ---
    heartbeat_interval_ms: int = 1500
    telemetry_rate_hz: int = 5
    ring_buffer_size: int = 300        # 60 s @ 5 Hz

    # --- Rate limits ---
    ice_config_rate_per_min: int = 5
    motor_rate_per_sec: int = 20

    # --- Safety thresholds (mirrored from Arduino, used for server-side gate) ---
    min_safe_distance_cm: int = 20

    # --- State file shared from P3 ---
    turn_status_file: str = "/run/rescue-robot/turn_status.json"

    # --- Logging ---
    log_level: str = "INFO"

    # --- Alert thresholds ---
    gas_warn: int = 300
    gas_crit: int = 600
    temp_warn_c: int = 45
    temp_crit_c: int = 55
    dist_warn_cm: int = 50
    dist_crit_cm: int = 20


def get_settings() -> Settings:
    # pydantic-settings caches env reads per instance; we instantiate lazily.
    return Settings()  # type: ignore[call-arg]
