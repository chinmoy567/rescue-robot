import { useEffect, useState } from "react";
import { iceConfigService } from "../services/IceConfigService";
import { useSessionStore } from "../stores/sessionStore";

interface Props {
  children: React.ReactNode;
}

export function SessionGate({ children }: Props) {
  const bootstrapped = useSessionStore((s) => s.bootstrapped);
  const authError = useSessionStore((s) => s.authError);
  const [attempting, setAttempting] = useState(true);

  useEffect(() => {
    iceConfigService.bootstrap()
      .catch(() => { /* errors land in authError via the service */ })
      .finally(() => setAttempting(false));
  }, []);

  if (bootstrapped) return <>{children}</>;

  return (
    <div className="h-full w-full flex flex-col items-center justify-center ink-grid">
      {/* Identifier — feels like a piece of gear, not a webapp */}
      <div className="mb-14 text-center">
        <div className="bracket-label mb-3">Rescue · Operator Console</div>
        <h1 className="font-display font-semibold text-5xl tracking-tight text-bone">
          <span className="italic font-normal text-dust">Console</span>{" "}
          <span className="text-ember">Offline</span>
        </h1>
      </div>

      <div className="w-[360px] rounded border border-rule bg-panel p-6 shadow-panel">
        {attempting && (
          <div className="flex items-center gap-3">
            <div className="h-2 w-2 rounded-full bg-amber animate-pulse-soft" />
            <div className="text-sm text-dust font-mono">
              Negotiating with robot…
            </div>
          </div>
        )}

        {!attempting && authError === "authentication_required" && (
          <>
            <div className="flex items-center gap-3 mb-3">
              <div className="h-2 w-2 rounded-full bg-ember" />
              <div className="text-sm text-bone font-mono">Access required</div>
            </div>
            <p className="text-sm text-dust leading-relaxed">
              You must sign in through your organisation's identity provider to
              operate this robot. If the sign-in page did not appear, your
              Cloudflare Access session has expired.
            </p>
            <button
              className="mt-5 w-full rounded border border-rule hover:border-ember bg-panelHi text-bone py-2 text-sm font-mono transition-colors"
              onClick={() => window.location.reload()}
            >
              Retry sign-in
            </button>
          </>
        )}

        {!attempting && authError === "rate_limited" && (
          <>
            <div className="flex items-center gap-3 mb-3">
              <div className="h-2 w-2 rounded-full bg-amber" />
              <div className="text-sm text-bone font-mono">Too many attempts</div>
            </div>
            <p className="text-sm text-dust leading-relaxed">
              Wait one minute and try again.
            </p>
          </>
        )}

        {!attempting && !authError && !bootstrapped && (
          <>
            <div className="flex items-center gap-3 mb-3">
              <div className="h-2 w-2 rounded-full bg-ember" />
              <div className="text-sm text-bone font-mono">
                Cannot reach robot
              </div>
            </div>
            <p className="text-sm text-dust leading-relaxed">
              The watchdog did not respond. Verify the robot is powered and the
              4G link is active.
            </p>
            <button
              className="mt-5 w-full rounded border border-rule hover:border-bone bg-panelHi text-bone py-2 text-sm font-mono transition-colors"
              onClick={() => window.location.reload()}
            >
              Retry
            </button>
          </>
        )}
      </div>

      <div className="mt-12 bracket-label">awaiting handshake · ice-config</div>
    </div>
  );
}
