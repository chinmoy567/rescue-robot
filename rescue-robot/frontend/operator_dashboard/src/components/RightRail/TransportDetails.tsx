import { useConnectionStore } from "../../stores/connectionStore";
import { TransportState } from "../../types/connection";

function TransportRow({ label, state, sub }: { label: string; state: TransportState; sub?: string }) {
  const dotColor = {
    UP: "bg-jade",
    DEGRADED: "bg-amber",
    DOWN: "bg-ember",
  }[state];

  const stateLabel = { UP: "up", DEGRADED: "degraded", DOWN: "down" }[state];

  return (
    <div className="flex items-center justify-between py-2 hairline-b last:shadow-none">
      <div className="flex items-center gap-2.5">
        <span className={`h-1.5 w-1.5 rounded-full ${dotColor}`} />
        <span className="font-mono text-xs text-bone uppercase tracking-wider">{label}</span>
      </div>
      <div className="flex items-baseline gap-2">
        <span className="num text-[11px] text-dust uppercase">{stateLabel}</span>
        {sub && <span className="num text-[10px] text-mute">{sub}</span>}
      </div>
    </div>
  );
}

export function TransportDetails() {
  const command = useConnectionStore((s) => s.command);
  const video = useConnectionStore((s) => s.video);
  const turn = useConnectionStore((s) => s.turn);
  const latency = useConnectionStore((s) => s.latency);
  const ice = useConnectionStore((s) => s.iceCandidateType);
  const reconnects = useConnectionStore((s) => s.reconnectAttempts);

  return (
    <div className="rounded border border-rule bg-panel p-4 shadow-panel">
      <div className="bracket-label mb-2">Transport · links</div>

      <TransportRow label="Command" state={command} sub={`${reconnects} retries`} />
      <TransportRow label="Video" state={video} sub={ice !== "unknown" ? ice : undefined} />
      <TransportRow label="Turn" state={turn} />

      <div className="mt-3 pt-3 hairline-t flex justify-between items-baseline">
        <span className="bracket-label">Latency</span>
        <div className="flex items-baseline gap-3 num text-xs">
          <span className="text-bone">{latency.last}</span>
          <span className="text-dust">p50 {latency.p50}</span>
          <span className="text-mute">p95 {latency.p95}</span>
          <span className="text-mute">ms</span>
        </div>
      </div>
    </div>
  );
}
