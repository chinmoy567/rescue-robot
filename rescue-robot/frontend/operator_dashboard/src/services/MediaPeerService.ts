import { useConnectionStore } from "../stores/connectionStore";
import { useSessionStore } from "../stores/sessionStore";
import { IceCandidateType } from "../types/connection";
import { apiUrl } from "./api";

export class MediaPeerService {
  private pc: RTCPeerConnection | null = null;
  private localStream: MediaStream | null = null;
  private remoteVideoEl: HTMLVideoElement | null = null;
  private remoteAudioEl: HTMLAudioElement | null = null;
  private statsInterval: number | null = null;

  attachVideoElement(el: HTMLVideoElement | null): void {
    this.remoteVideoEl = el;
  }
  attachAudioElement(el: HTMLAudioElement | null): void {
    this.remoteAudioEl = el;
  }

  async connect(): Promise<void> {
    const iceConfig = useSessionStore.getState().iceConfig;
    if (!iceConfig) throw new Error("no_ice_config");

    this.pc = new RTCPeerConnection({
      iceServers: iceConfig.ice_servers,
      iceTransportPolicy: iceConfig.ice_transport_policy,
    });

    this.pc.ontrack = (ev) => {
      if (ev.track.kind === "video" && this.remoteVideoEl) {
        this.remoteVideoEl.srcObject = ev.streams[0];
      } else if (ev.track.kind === "audio" && this.remoteAudioEl) {
        this.remoteAudioEl.srcObject = ev.streams[0];
      }
    };

    this.pc.oniceconnectionstatechange = () => {
      const st = this.pc?.iceConnectionState;
      const conn = useConnectionStore.getState();
      switch (st) {
        case "connected":
        case "completed":
          conn.setVideo("UP");
          break;
        case "checking":
        case "new":
          conn.setVideo("DEGRADED");
          break;
        case "disconnected":
          conn.setVideo("DEGRADED");
          break;
        default:
          conn.setVideo("DOWN");
      }
    };

    // Acquire operator's camera + mic for the victim display
    this.localStream = await navigator.mediaDevices.getUserMedia({
      video: { width: 640, height: 480, frameRate: 10 },
      audio: true,
    });
    for (const track of this.localStream.getTracks()) {
      this.pc.addTrack(track, this.localStream);
    }

    // Receive-only transceivers for robot → operator
    this.pc.addTransceiver("video", { direction: "recvonly" });
    this.pc.addTransceiver("audio", { direction: "recvonly" });

    const offer = await this.pc.createOffer();
    await this.pc.setLocalDescription(offer);

    const resp = await fetch(apiUrl("/webrtc/offer"), {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sdp: offer.sdp, type: offer.type }),
    });
    if (!resp.ok) throw new Error(`offer_rejected_${resp.status}`);
    const answer = await resp.json();
    await this.pc.setRemoteDescription(answer);

    this.startStatsLoop();
  }

  async restartIce(): Promise<void> {
    if (!this.pc) return;
    const offer = await this.pc.createOffer({ iceRestart: true });
    await this.pc.setLocalDescription(offer);
    const resp = await fetch(apiUrl("/webrtc/offer"), {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sdp: offer.sdp, type: offer.type }),
    });
    if (!resp.ok) throw new Error(`ice_restart_rejected_${resp.status}`);
    const answer = await resp.json();
    await this.pc.setRemoteDescription(answer);
  }

  destroy(): void {
    if (this.statsInterval !== null) {
      clearInterval(this.statsInterval);
      this.statsInterval = null;
    }
    if (this.localStream) {
      for (const track of this.localStream.getTracks()) track.stop();
      this.localStream = null;
    }
    if (this.pc) {
      this.pc.close();
      this.pc = null;
    }
  }

  private startStatsLoop(): void {
    if (this.statsInterval !== null) return;
    this.statsInterval = window.setInterval(async () => {
      if (!this.pc) return;
      try {
        const stats = await this.pc.getStats();
        let sel: IceCandidateType = "unknown";
        stats.forEach((r: any) => {
          if (r.type === "candidate-pair" && r.state === "succeeded" && r.nominated) {
            const local = stats.get(r.localCandidateId);
            if (local) sel = (local.candidateType as IceCandidateType) || "unknown";
          }
        });
        useConnectionStore.getState().setIceCandidateType(sel);
      } catch {
        // ignore
      }
    }, 3000) as unknown as number;
  }
}

export const mediaPeer = new MediaPeerService();
