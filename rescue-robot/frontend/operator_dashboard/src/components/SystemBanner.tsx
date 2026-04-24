import { useAlertsStore } from "../stores/alertsStore";
import { useConnectionStore } from "../stores/connectionStore";
import { useTelemetryStore } from "../stores/telemetryStore";
import { useMissionState } from "../selectors/missionState";

export function SystemBanner() {
  const mission = useMissionState();
  if (mission !== "STOP") return null;

  const cmd = useConnectionStore((s) => s.command);
  const stale = useTelemetryStore((s) => s.stale);
  const crit = useAlertsStore((s) => s.active.find((a) => a.severity === "critical"));

  let reason = "Motion disabled";
  if (cmd === "DOWN") reason = "Command link lost — motion disabled";
  else if (stale) reason = "Telemetry stale — motion disabled";
  else if (crit) reason = `${crit.sensor.toUpperCase()} critical — ${crit.message}`;

  return (
    <div className="w-full bg-ember text-ink py-2 px-4 flex items-center gap-4 shadow-panel relative z-10">
      <span className="font-mono text-xs tracking-[0.3em]">◆ STOP</span>
      <span className="font-display italic text-sm">{reason}</span>
      <span className="ml-auto bracket-label !text-ink/70 !before:opacity-50 !after:opacity-50">
        operator action required
      </span>
    </div>
  );
}
