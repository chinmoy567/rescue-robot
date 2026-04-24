"""
P2 entry point.

Two uvicorn servers in one process:
  - 127.0.0.1:8002  — FastAPI with /webrtc/offer, /webrtc/victim-offer, /healthz
  - 127.0.0.1:8088  — Static file server (victim display HTML/CSS/JS)

We run both with uvicorn.Server so we can share a single asyncio loop and
shut them down together. The media sources (camera + mic) are opened once
and shared via MediaRelay.

Exit codes (contract with P3):
  0   clean
  1   generic crash
  2   config error
  4   camera/ALSA open failed
  100 fatal (do not respawn)
"""
from __future__ import annotations

import asyncio
import sys
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from p2_media_server import health, sdp_handler
from p2_media_server.config import get_settings
from p2_media_server.hw_encoder import install_hw_h264_encoder
from p2_media_server.media_sources import MediaSources
from p2_media_server.operator_bridge import OperatorTracksBridge
from p2_media_server.peer_connection import PcTracker
from p2_media_server.victim_display import build_app as build_victim_app
from shared.cf_access import CfAccessVerifier
from shared.logging_setup import configure_logging, get_logger

log = get_logger(__name__)


def build_media_app(
    *,
    settings,
    verifier,
    sources: MediaSources,
    tracker: PcTracker,
    bridge: OperatorTracksBridge,
    encoder_name: str,
) -> FastAPI:

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        log.info("p2_starting",
                 p2_port=settings.p2_port,
                 victim_port=settings.victim_display_port,
                 encoder=encoder_name)
        yield
        log.info("p2_shutting_down")
        await tracker.close_all()

    app = FastAPI(title="rescue-robot-p2", version=health.VERSION, lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "https://dashboard.example.com",
            "http://localhost:5173",
        ],
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )

    app.include_router(health.build_router(
        sources=sources, tracker=tracker, encoder_name=encoder_name,
    ))
    app.include_router(sdp_handler.build_router(
        settings=settings, verifier=verifier, sources=sources,
        tracker=tracker, bridge=bridge,
    ))
    return app


async def _run_both_servers(media_app, victim_app, settings) -> None:
    media_cfg = uvicorn.Config(
        media_app, host=settings.p2_host, port=settings.p2_port,
        log_config=None, access_log=False,
    )
    victim_cfg = uvicorn.Config(
        victim_app,
        host=settings.victim_display_host,
        port=settings.victim_display_port,
        log_config=None, access_log=False,
    )
    media_server = uvicorn.Server(media_cfg)
    victim_server = uvicorn.Server(victim_cfg)

    await asyncio.gather(
        media_server.serve(),
        victim_server.serve(),
    )


def main() -> None:
    try:
        settings = get_settings()
    except Exception as e:
        print(f"FATAL: config load failed: {e}", file=sys.stderr)
        sys.exit(100)

    configure_logging("p2", level=settings.log_level)

    # Install hardware H.264 encoder BEFORE any RTCPeerConnection exists.
    encoder_name = install_hw_h264_encoder(settings)

    # Open camera + mic once; shared by all peer connections via MediaRelay.
    sources = MediaSources(settings)
    sources.open()
    if not sources.camera_opened:
        log.error("camera_open_failed_exit_4")
        sys.exit(4)

    tracker = PcTracker()
    bridge = OperatorTracksBridge()
    verifier = CfAccessVerifier(
        team_domain=f"{settings.cf_access_team}.cloudflareaccess.com",
        audience=settings.cf_access_aud,
    )

    media_app = build_media_app(
        settings=settings, verifier=verifier, sources=sources,
        tracker=tracker, bridge=bridge, encoder_name=encoder_name,
    )
    victim_app = build_victim_app()

    try:
        asyncio.run(_run_both_servers(media_app, victim_app, settings))
    except KeyboardInterrupt:
        sys.exit(0)


if __name__ == "__main__":
    main()
