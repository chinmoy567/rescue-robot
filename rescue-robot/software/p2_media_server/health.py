"""/healthz for P2."""
from __future__ import annotations

import time

from fastapi import APIRouter, Response

from p2_media_server.media_sources import MediaSources
from p2_media_server.peer_connection import PcTracker

VERSION = "1.0.0"
START_TS = time.time()


def build_router(
    *,
    sources: MediaSources,
    tracker: PcTracker,
    encoder_name: str,
) -> APIRouter:
    router = APIRouter()

    @router.get("/healthz")
    async def healthz(response: Response) -> dict:
        camera_ok = sources.camera_opened
        mic_ok = sources.mic_opened
        pc_count = tracker.count()
        ice_states = tracker.ice_states()

        if not camera_ok:
            status_str = "error"
        elif pc_count > 0 and all(s in ("failed", "closed") for s in ice_states):
            status_str = "degraded"
        else:
            status_str = "ok"

        if status_str == "error":
            response.status_code = 503

        return {
            "status": status_str,
            "camera_opened": camera_ok,
            "mic_opened": mic_ok,
            "speaker_opened": mic_ok,          # same ALSA device
            "active_peer_connections": pc_count,
            "ice_states": ice_states,
            "encoder": encoder_name,
            "uptime_s": int(time.time() - START_TS),
            "version": VERSION,
        }

    return router
