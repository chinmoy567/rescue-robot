import { useSessionStore } from "../../stores/sessionStore";
import { MissionStateIndicator } from "./MissionStateIndicator";

export function TopBar() {
  const email = useSessionStore((s) => s.operatorEmail);
  const expiresAt = useSessionStore((s) => s.expiresAt);

  const expiresText = expiresAt
    ? new Date(expiresAt * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
    : "—";

  return (
    <header className="flex items-center justify-between px-6 py-4 hairline-b bg-ink">
      <div className="flex items-center gap-6">
        {/* Wordmark */}
        <div className="flex items-baseline gap-2">
          <span className="font-display italic text-2xl font-normal text-bone">
            Rescue
          </span>
          <span className="font-mono text-[10px] tracking-[0.3em] text-mute uppercase">
            Operator
          </span>
        </div>

        {/* Session meta — kept small, never dominant */}
        <div className="hidden lg:flex items-center gap-4 text-xs font-mono text-mute">
          <span className="bracket-label">op</span>
          <span className="text-dust truncate max-w-[180px]">{email || "local-dev"}</span>
          <span className="h-3 w-px bg-rule" />
          <span className="bracket-label">session · exp</span>
          <span className="text-dust">{expiresText}</span>
        </div>
      </div>

      <MissionStateIndicator />
    </header>
  );
}
