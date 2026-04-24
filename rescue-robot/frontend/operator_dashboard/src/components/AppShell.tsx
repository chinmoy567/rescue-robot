import { useEffect } from "react";
import { SessionGate } from "./SessionGate";
import { SystemBanner } from "./SystemBanner";
import { TopBar } from "./TopBar";
import { MainSurface } from "./MainSurface";
import { RightRail } from "./RightRail";
import { controlSocket } from "../services/ControlSocketService";
import { mediaPeer } from "../services/MediaPeerService";
import { useSessionStore } from "../stores/sessionStore";
import { useKeyboardControls } from "../hooks/useKeyboardControls";
import { useAlertBeep } from "../hooks/useAlertBeep";

export function AppShell() {
  const iceConfig = useSessionStore((s) => s.iceConfig);

  // Keyboard + audio hooks (must be inside session gate)
  useKeyboardControls();
  useAlertBeep();

  // Once ICE config arrives, open WS and WebRTC in parallel
  useEffect(() => {
    if (!iceConfig) return;

    controlSocket.connect();
    mediaPeer.connect().catch((e) => {
      // eslint-disable-next-line no-console
      console.error("media peer connect failed:", e);
    });

    return () => {
      controlSocket.disconnect();
      mediaPeer.destroy();
    };
  }, [iceConfig]);

  return (
    <SessionGate>
      <div className="h-full flex flex-col bg-ink ink-grid">
        <TopBar />
        <SystemBanner />
        <div className="flex-1 flex overflow-hidden">
          <MainSurface />
          <RightRail />
        </div>
      </div>
    </SessionGate>
  );
}
