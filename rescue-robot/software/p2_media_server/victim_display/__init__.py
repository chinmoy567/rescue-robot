"""
Victim Display — local HTTP server that the Chromium kiosk loads.

Runs on 127.0.0.1:8088. Not exposed through cloudflared. The kiosk opens
http://127.0.0.1:8088/ on the Pi's HDMI output and calls our
/webrtc/victim-offer endpoint on P2 (port 8002) to receive the operator's
video + audio.

The UI is intentionally calm: just the operator's video full-screen, with
a small status badge in the corner that never says anything scary to the
trapped person.
"""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from shared.logging_setup import get_logger

log = get_logger(__name__)

STATIC_DIR = Path(__file__).parent / "static"


def build_app() -> FastAPI:
    app = FastAPI(title="rescue-robot-victim-display", docs_url=None, redoc_url=None)
    app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")
    return app
