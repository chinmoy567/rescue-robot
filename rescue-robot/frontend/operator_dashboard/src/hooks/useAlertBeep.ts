import { useEffect, useRef } from "react";
import { useAlertsStore } from "../stores/alertsStore";

/**
 * When a new critical alert appears, play a short double-beep. We use the
 * Web Audio API so there's no asset dependency and we can tune the timbre.
 *
 * The sound is deliberately musical (F5 → C5) and NOT a panic siren. An
 * operator hearing siren-tone alarms all day becomes numb to them. A
 * short, low, warm-timbre chime is attention-grabbing without being
 * stressful.
 */
export function useAlertBeep(): void {
  const audioCtxRef = useRef<AudioContext | null>(null);
  const lastCriticalId = useRef<string | null>(null);

  useEffect(() => {
    const unsub = useAlertsStore.subscribe((state) => {
      const critical = state.active.find((a) => a.severity === "critical");
      if (!critical) return;
      if (critical.alert_id === lastCriticalId.current) return;
      lastCriticalId.current = critical.alert_id;
      playBeep(audioCtxRef);
    });
    return unsub;
  }, []);
}

function playBeep(ref: React.MutableRefObject<AudioContext | null>): void {
  try {
    if (!ref.current) {
      const AC = (window.AudioContext || (window as any).webkitAudioContext) as typeof AudioContext;
      ref.current = new AC();
    }
    const ctx = ref.current!;

    const tone = (freq: number, startOffset: number, duration: number) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.value = freq;

      const t0 = ctx.currentTime + startOffset;
      gain.gain.setValueAtTime(0, t0);
      gain.gain.linearRampToValueAtTime(0.25, t0 + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.001, t0 + duration);

      osc.connect(gain).connect(ctx.destination);
      osc.start(t0);
      osc.stop(t0 + duration + 0.05);
    };

    tone(698, 0.0, 0.22);     // F5
    tone(523, 0.22, 0.32);    // C5 — slightly longer, lower
  } catch {
    /* silent on any audio-context failure */
  }
}
