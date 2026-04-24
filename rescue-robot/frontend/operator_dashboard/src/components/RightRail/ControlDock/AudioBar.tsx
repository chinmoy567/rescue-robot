import { useState } from "react";

export function AudioBar() {
  const [muted, setMuted] = useState(false);

  const toggle = () => {
    // Mute/unmute the local mic track. MediaPeerService owns the stream,
    // so we find the current local tracks and flip enabled flags.
    const peer = (window as any).__rescue_peer as RTCPeerConnection | undefined;
    const senders = peer?.getSenders() ?? [];
    for (const s of senders) {
      if (s.track && s.track.kind === "audio") {
        s.track.enabled = muted;   // about to toggle
      }
    }
    setMuted(!muted);
  };

  return (
    <div className="rounded border border-rule bg-panel p-4 shadow-panel">
      <div className="bracket-label mb-3">Voice link</div>

      <button
        onClick={toggle}
        className={`w-full h-12 rounded border font-mono text-xs tracking-[0.2em] transition-colors
          ${muted
            ? "border-rule bg-panel text-mute hover:border-bone hover:text-bone"
            : "border-jade bg-[#0F1F13] text-jade hover:bg-[#133026]"}`}
      >
        {muted ? "◇ MIC MUTED" : "◆ MIC LIVE"}
      </button>

      <div className="mt-3 bracket-label text-center">
        opus 32k · bidirectional
      </div>
    </div>
  );
}
