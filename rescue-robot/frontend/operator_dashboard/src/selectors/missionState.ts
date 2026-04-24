import { useAlertsStore } from "../stores/alertsStore";
import { useConnectionStore } from "../stores/connectionStore";
import { useTelemetryStore } from "../stores/telemetryStore";
import { MissionState } from "../types/connection";

/**
 * The operator sees exactly ONE state indicator.
 *
 * This function folds three transport states + alerts + telemetry freshness
 * into a single discrete value. The rule is intentionally conservative:
 * any critical alert, any DOWN command path, or stale telemetry forces STOP.
 */
export function useMissionState(): MissionState {
  const cmd = useConnectionStore((s) => s.command);
  const video = useConnectionStore((s) => s.video);
  const turn = useConnectionStore((s) => s.turn);
  const stale = useTelemetryStore((s) => s.stale);
  const hasCritical = useAlertsStore((s) => s.active.some((a) => a.severity === "critical"));

  // BOOTING: still waiting for the first successful bootstrap
  if (cmd === "DOWN" && video === "DOWN" && turn === "DOWN") return "BOOTING";

  // STOP: hard-safety states
  if (hasCritical) return "STOP";
  if (cmd === "DOWN") return "STOP";
  if (stale) return "STOP";

  // LIMITED: driveable but media impaired
  if (video === "DOWN" || turn === "DOWN") return "DRIVING_LIMITED";
  if (video === "DEGRADED" || turn === "DEGRADED") return "DRIVING_LIMITED";

  // Ready but no video yet — probably in the handshake window
  if (video !== "UP" && cmd === "UP") return "READY";

  return "DRIVING";
}

export function isMotorEnabled(state: MissionState): boolean {
  return state === "READY" || state === "DRIVING" || state === "DRIVING_LIMITED";
}

/**
 * In DRIVING_LIMITED we deliberately cap operator speed. Less video feedback =
 * less speed available.
 */
export function maxSpeedForState(state: MissionState): number {
  switch (state) {
    case "DRIVING":          return 200;
    case "DRIVING_LIMITED":  return 120;
    case "READY":            return 120;
    default:                 return 0;
  }
}
