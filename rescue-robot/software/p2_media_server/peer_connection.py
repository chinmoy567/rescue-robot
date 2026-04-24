"""
RTCPeerConnection factory.

Each incoming SDP offer creates a new peer connection. We track all active
PCs so we can:
  - Return accurate /healthz stats (active_peer_connections, ice_state).
  - Close them cleanly on shutdown.

ICE transport policy notes
--------------------------
aiortc's Python RTCConfiguration does NOT accept an `iceTransportPolicy`
field in the API (as of 1.9). We can't force the server side to only use
relay candidates directly. But:

  - The browser sets `iceTransportPolicy: "relay"` in its own config, which
    means the browser will only offer relay candidates.
  - ICE completes when at least one candidate pair works. If the browser
    only offers relay candidates, that's what gets used regardless of what
    aiortc offers.

So this works correctly end-to-end even without server-side filtering.
"""
from __future__ import annotations

import asyncio
from typing import Iterable

from aiortc import RTCConfiguration, RTCIceServer, RTCPeerConnection, RTCSessionDescription

from p2_media_server.config import Settings
from p2_media_server.media_sources import MediaSources
from p2_media_server.speaker_sink import SpeakerSink
from shared.logging_setup import get_logger
from shared.turn_creds import make_turn_credential

log = get_logger(__name__)


class PcTracker:
    """Tracks all live peer connections, plus their speaker sinks."""

    def __init__(self) -> None:
        self._pcs: set[RTCPeerConnection] = set()
        self._sinks: dict[RTCPeerConnection, SpeakerSink] = {}

    def register(self, pc: RTCPeerConnection, sink: SpeakerSink | None) -> None:
        self._pcs.add(pc)
        if sink is not None:
            self._sinks[pc] = sink

    async def unregister(self, pc: RTCPeerConnection) -> None:
        self._pcs.discard(pc)
        sink = self._sinks.pop(pc, None)
        if sink is not None:
            await sink.stop()

    def count(self) -> int:
        return len(self._pcs)

    def ice_states(self) -> list[str]:
        return [pc.iceConnectionState for pc in self._pcs]

    async def close_all(self) -> None:
        tasks = [self._close_one(pc) for pc in list(self._pcs)]
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def _close_one(self, pc: RTCPeerConnection) -> None:
        try:
            await pc.close()
        except Exception:
            pass
        await self.unregister(pc)


def _build_rtc_config(settings: Settings, user_id: str) -> RTCConfiguration:
    """Derive a fresh TURN credential for each PC, same secret P1 uses."""
    cred = make_turn_credential(
        user_id=user_id,
        secret=settings.turn_static_auth_secret,
        ttl_seconds=settings.turn_ttl_seconds,
    )
    primary_urls = [u.strip() for u in settings.turn_primary_urls.split(",") if u.strip()]
    backup_urls = [u.strip() for u in settings.turn_backup_urls.split(",") if u.strip()]

    servers: list[RTCIceServer] = [
        RTCIceServer(urls=primary_urls, username=cred.username, credential=cred.password)
    ]
    if backup_urls:
        servers.append(
            RTCIceServer(urls=backup_urls, username=cred.username, credential=cred.password)
        )
    return RTCConfiguration(iceServers=servers)


async def create_operator_pc(
    *,
    offer_sdp: str,
    offer_type: str,
    settings: Settings,
    sources: MediaSources,
    tracker: PcTracker,
    operator_id: str,
) -> dict:
    """
    Create a new RTCPeerConnection for an operator (bidirectional audio,
    robot→operator video, operator→victim video via separate PC).

    Returns the answer SDP as a dict {sdp, type}.
    """
    rtc_cfg = _build_rtc_config(settings, operator_id)
    pc = RTCPeerConnection(configuration=rtc_cfg)

    speaker = SpeakerSink(settings)

    # Outbound tracks: robot camera + mic -> operator
    video = sources.relay_video()
    audio = sources.relay_audio()
    if video is not None:
        pc.addTrack(video)
    if audio is not None:
        pc.addTrack(audio)

    # Inbound handler: operator mic -> USB speaker on robot
    @pc.on("track")
    async def on_track(track):  # type: ignore[no-untyped-def]
        log.info("track_received", kind=track.kind, operator=operator_id)
        if track.kind == "audio":
            await speaker.attach_track(track)

    @pc.on("connectionstatechange")
    async def on_connection_state():  # type: ignore[no-untyped-def]
        log.info(
            "operator_pc_state",
            state=pc.connectionState,
            operator=operator_id,
        )
        if pc.connectionState in ("failed", "closed"):
            await tracker.unregister(pc)

    tracker.register(pc, speaker)

    await pc.setRemoteDescription(RTCSessionDescription(sdp=offer_sdp, type=offer_type))
    answer = await pc.createAnswer()
    await pc.setLocalDescription(answer)

    return {"sdp": pc.localDescription.sdp, "type": pc.localDescription.type}


async def create_victim_pc(
    *,
    offer_sdp: str,
    offer_type: str,
    tracker: PcTracker,
    operator_video_track,
    operator_audio_track,
) -> dict:
    """
    Victim display PC. Local loopback only (127.0.0.1:8088), so no TURN.

    Receives the operator's outbound video+audio (which came from the
    operator's PC via the same process) and plays them on the HDMI LCD.
    """
    # No ICE servers — all-local connection, STUN unnecessary, TURN forbidden.
    pc = RTCPeerConnection(configuration=RTCConfiguration(iceServers=[]))

    if operator_video_track is not None:
        pc.addTrack(operator_video_track)
    if operator_audio_track is not None:
        pc.addTrack(operator_audio_track)

    @pc.on("connectionstatechange")
    async def on_state():  # type: ignore[no-untyped-def]
        log.info("victim_pc_state", state=pc.connectionState)
        if pc.connectionState in ("failed", "closed"):
            await tracker.unregister(pc)

    tracker.register(pc, None)

    await pc.setRemoteDescription(RTCSessionDescription(sdp=offer_sdp, type=offer_type))
    answer = await pc.createAnswer()
    await pc.setLocalDescription(answer)
    return {"sdp": pc.localDescription.sdp, "type": pc.localDescription.type}
