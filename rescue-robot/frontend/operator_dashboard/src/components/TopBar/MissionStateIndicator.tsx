import { useMissionState } from "../../selectors/missionState";

const STYLES: Record<string, { bg: string; dot: string; label: string; sub: string }> = {
  BOOTING: {
    bg: "bg-panelHi border-rule",
    dot: "bg-mute",
    label: "BOOTING",
    sub: "establishing link",
  },
  READY: {
    bg: "bg-panelHi border-rule",
    dot: "bg-ice animate-pulse-soft",
    label: "READY",
    sub: "awaiting video",
  },
  DRIVING: {
    bg: "bg-[#11231A] border-[#1A3A26]",
    dot: "bg-jade",
    label: "DRIVING",
    sub: "all links nominal",
  },
  DRIVING_LIMITED: {
    bg: "bg-[#2A1F0E] border-[#4A3616]",
    dot: "bg-amber",
    label: "LIMITED",
    sub: "media degraded — drive slow",
  },
  STOP: {
    bg: "bg-[#2A1111] border-[#4A1B1B]",
    dot: "bg-ember",
    label: "STOP",
    sub: "motion disabled",
  },
};

export function MissionStateIndicator() {
  const state = useMissionState();
  const s = STYLES[state];

  return (
    <div
      className={`flex items-center gap-4 rounded border ${s.bg} px-4 py-2 shadow-panel transition-colors duration-300`}
    >
      <span className={`h-2.5 w-2.5 rounded-full ${s.dot}`} />
      <div className="flex flex-col leading-none">
        <span className="font-mono font-semibold text-sm tracking-widest text-bone">
          {s.label}
        </span>
        <span className="mt-0.5 text-[11px] text-mute font-mono">{s.sub}</span>
      </div>
    </div>
  );
}
