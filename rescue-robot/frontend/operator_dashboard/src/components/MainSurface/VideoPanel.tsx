import { useEffect, useRef } from "react";
import { useConnectionStore } from "../../stores/connectionStore";
import { mediaPeer } from "../../services/MediaPeerService";

export function VideoPanel() {
  const videoRef = useRef<HTMLVideoElement>(null);
  const audioRef = useRef<HTMLAudioElement>(null);
  const videoState = useConnectionStore((s) => s.video);

  useEffect(() => {
    mediaPeer.attachVideoElement(videoRef.current);
    mediaPeer.attachAudioElement(audioRef.current);
  }, []);

  return (
    <div className="relative flex-1 bg-ink rounded border border-rule overflow-hidden shadow-panel scanlines">
      <video
        ref={videoRef}
        autoPlay
        playsInline
        muted={false}
        className="absolute inset-0 w-full h-full object-cover bg-panel"
      />
      <audio ref={audioRef} autoPlay />

      {/* Crosshair — minimal, centred, to anchor the operator's eye */}
      <div className="absolute inset-0 pointer-events-none flex items-center justify-center">
        <div className="h-[1px] w-8 bg-bone/15" />
        <div className="w-[1px] h-8 bg-bone/15 absolute" />
      </div>

      {/* Corner frames */}
      <div className="absolute top-3 left-3 w-6 h-6 border-t border-l border-bone/20" />
      <div className="absolute top-3 right-3 w-6 h-6 border-t border-r border-bone/20" />
      <div className="absolute bottom-3 left-3 w-6 h-6 border-b border-l border-bone/20" />
      <div className="absolute bottom-3 right-3 w-6 h-6 border-b border-r border-bone/20" />

      {/* Label pill */}
      <div className="absolute top-3 left-1/2 -translate-x-1/2 bracket-label">
        Front camera · H.264 · 480p
      </div>

      {/* Overlay states */}
      {videoState !== "UP" && (
        <div className="absolute inset-0 flex items-center justify-center bg-ink/70 backdrop-blur-sm">
          <div className="text-center">
            <div className="h-3 w-3 rounded-full bg-amber mx-auto mb-4 animate-pulse-soft" />
            <div className="font-display italic text-3xl text-bone mb-1">
              {videoState === "DOWN" && "No signal"}
              {videoState === "DEGRADED" && "Reconnecting…"}
            </div>
            <div className="bracket-label">
              {videoState === "DOWN" && "peer connection lost"}
              {videoState === "DEGRADED" && "ICE renegotiation"}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
