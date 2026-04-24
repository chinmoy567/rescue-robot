import { useAlertsStore } from "../../stores/alertsStore";
import { controlSocket } from "../../services/ControlSocketService";

export function AlertBanner() {
  const alerts = useAlertsStore((s) => s.active);
  const ack = useAlertsStore((s) => s.acknowledge);

  if (!alerts.length) return null;

  // Show the most severe, most recent first
  const sorted = [...alerts].sort((a, b) => {
    const sev = { critical: 0, warning: 1 };
    const sa = sev[a.severity];
    const sb = sev[b.severity];
    if (sa !== sb) return sa - sb;
    return b.ts - a.ts;
  });

  return (
    <div className="flex flex-col gap-2">
      {sorted.map((a) => {
        const isCrit = a.severity === "critical";
        const ring = isCrit
          ? "border-ember bg-[#2A0F10]"
          : "border-amber/60 bg-[#231B0A]";
        const dot = isCrit ? "bg-ember" : "bg-amber";

        return (
          <div
            key={a.alert_id}
            className={`flex items-center gap-3 rounded border ${ring} px-3 py-2 shadow-panel`}
          >
            <span className={`h-2 w-2 rounded-full ${dot} ${isCrit ? "animate-pulse-soft" : ""}`} />
            <div className="flex-1 min-w-0">
              <div className="bracket-label">
                {a.sensor} · {a.severity}
              </div>
              <div className="text-sm text-bone mt-0.5 truncate">{a.message}</div>
            </div>
            <div className="num text-xs text-dust">
              {a.value}{a.threshold ? ` / ${a.threshold}` : ""}
            </div>
            {!a.acknowledged && (
              <button
                className="text-[10px] font-mono text-mute hover:text-bone px-2 py-1 border border-rule rounded"
                onClick={() => {
                  ack(a.alert_id);
                  controlSocket.ackAlert(a.alert_id);
                }}
              >
                ACK
              </button>
            )}
          </div>
        );
      })}
    </div>
  );
}
