"""
/webrtc/offer       — operator browser posts SDP offer, gets answer.
/webrtc/victim-offer — victim display (Chromium kiosk) posts SDP offer.

Both handlers share the same PC tracker. Operator endpoint requires a valid
Cf Access JWT (except from localhost for dev). Victim endpoint only accepts
connections from 127.0.0.1 (cloudflared never proxies this path because it
isn't in the ingress config).
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request, status

from p2_media_server.config import Settings
from p2_media_server.media_sources import MediaSources
from p2_media_server.operator_bridge import OperatorTracksBridge
from p2_media_server.peer_connection import (
    PcTracker,
    create_operator_pc,
    create_victim_pc,
)
from shared.cf_access import CfAccessError, CfAccessVerifier
from shared.logging_setup import get_logger

log = get_logger(__name__)


def build_router(
    *,
    settings: Settings,
    verifier: CfAccessVerifier,
    sources: MediaSources,
    tracker: PcTracker,
    bridge: OperatorTracksBridge,
) -> APIRouter:
    router = APIRouter()

    @router.post("/webrtc/offer")
    async def operator_offer(request: Request) -> dict[str, Any]:
        # Auth
        token = request.headers.get("cf-access-jwt-assertion", "")
        client_host = request.client.host if request.client else ""
        if not token:
            if client_host not in ("127.0.0.1", "::1"):
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, "cf_access_required")
            operator_id = "local-dev"
        else:
            try:
                identity = verifier.verify(token)
                operator_id = identity.email
            except CfAccessError as e:
                raise HTTPException(status.HTTP_401_UNAUTHORIZED, f"jwt_invalid: {e}") from e

        body = await request.json()
        if "sdp" not in body or "type" not in body:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "sdp_and_type_required")

        answer = await create_operator_pc(
            offer_sdp=body["sdp"],
            offer_type=body["type"],
            settings=settings,
            sources=sources,
            tracker=tracker,
            operator_id=operator_id,
        )
        return answer

    @router.post("/webrtc/victim-offer")
    async def victim_offer(request: Request) -> dict[str, Any]:
        client_host = request.client.host if request.client else ""
        if client_host not in ("127.0.0.1", "::1"):
            # Must only be reachable from the local kiosk
            raise HTTPException(status.HTTP_403_FORBIDDEN, "localhost_only")

        body = await request.json()
        if "sdp" not in body or "type" not in body:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "sdp_and_type_required")

        # Wait for operator tracks to exist (victim kiosk might load before
        # operator connects). Bounded wait; if timeout, still create PC with
        # whatever is available (possibly nothing — victim sees waiting UI).
        await bridge.wait_for_tracks(timeout_s=15.0)

        answer = await create_victim_pc(
            offer_sdp=body["sdp"],
            offer_type=body["type"],
            tracker=tracker,
            operator_video_track=bridge.video,
            operator_audio_track=bridge.audio,
        )
        return answer

    return router
