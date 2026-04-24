import { create } from "zustand";
import { Snapshot } from "../types/telemetry";

const RING_SIZE = 600;   // 2 min @ 5 Hz

interface TelemetryState {
  ring: Snapshot[];
  lastServerTs: number;
  stale: boolean;

  append: (s: Snapshot) => void;
  ingestBuffered: (snaps: Snapshot[]) => void;
  setStale: (stale: boolean) => void;
}

export const useTelemetryStore = create<TelemetryState>((set, get) => ({
  ring: [],
  lastServerTs: 0,
  stale: false,

  append: (s) => {
    const ring = get().ring;
    const next = ring.length < RING_SIZE ? [...ring, s] : [...ring.slice(1), s];
    set({ ring: next, lastServerTs: s.server_ts, stale: false });
  },

  ingestBuffered: (snaps) => {
    if (!snaps.length) return;
    const ring = get().ring;
    const merged = [...ring, ...snaps]
      .sort((a, b) => a.server_ts - b.server_ts)
      .slice(-RING_SIZE);
    set({
      ring: merged,
      lastServerTs: Math.max(get().lastServerTs, snaps[snaps.length - 1].server_ts),
    });
  },

  setStale: (stale) => set({ stale }),
}));

// Selectors — called inside components to avoid recomputing on every tick
export const selectLatest = (s: TelemetryState): Snapshot | null =>
  s.ring.length ? s.ring[s.ring.length - 1] : null;

export const selectGpsTrack = (s: TelemetryState): Array<[number, number]> =>
  s.ring
    .filter((x) => x.lat !== null && x.lon !== null && x.gps_fix > 0)
    .map((x) => [x.lat as number, x.lon as number]);
