"""P3 watchdog configuration."""
from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file="/etc/rescue-robot/.env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Binding for P3's own /healthz
    p3_host: str = "127.0.0.1"
    p3_port: int = 8003

    # Paths to the venvs + source
    python_bin: str = "/opt/rescue-robot/venv/bin/python"
    software_dir: str = "/opt/rescue-robot/software"

    # Endpoints P3 probes
    p1_health_url: str = "http://127.0.0.1:8001/healthz"
    p2_health_url: str = "http://127.0.0.1:8002/healthz"
    cloudflared_metrics_url: str = "http://127.0.0.1:2000/ready"

    # Prerequisites (devices that must exist before we spawn children)
    arduino_device: str = "/dev/ttyACM0"
    gps_device: str = "/dev/serial0"
    camera_device: str = "/dev/video0"

    # Cadences (seconds)
    liveness_interval_s: int = 5
    health_interval_s: int = 10
    turn_interval_s: int = 30
    tunnel_interval_s: int = 60

    # Failure thresholds (consecutive failed polls before action)
    frozen_strikes: int = 3            # 3 × 10s = 30s before SIGKILL
    tunnel_strikes: int = 2            # 2 × 60s = 120s before restart
    turn_strikes: int = 2

    # TURN probe targets (host:port)
    turn_primary_host: str = "primary.relay.metered.ca"
    turn_primary_port: int = 3478
    turn_backup_host: str = ""
    turn_backup_port: int = 3478

    # Shared state file (tmpfs, atomic writes)
    turn_status_file: str = "/run/rescue-robot/turn_status.json"
    p3_status_file: str = "/run/rescue-robot/p3_status.json"

    log_level: str = "INFO"


def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
