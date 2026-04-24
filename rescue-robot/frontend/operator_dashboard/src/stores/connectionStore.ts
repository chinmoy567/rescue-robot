import { create } from "zustand";
import { IceCandidateType, LatencySample, TransportState } from "../types/connection";

interface ConnectionState {
  command: TransportState;
  video: TransportState;
  turn: TransportState;

  latency: LatencySample;
  iceCandidateType: IceCandidateType;
  reconnectAttempts: number;

  setCommand: (s: TransportState) => void;
  setVideo: (s: TransportState) => void;
  setTurn: (s: TransportState) => void;
  recordLatency: (ms: number) => void;
  setIceCandidateType: (t: IceCandidateType) => void;
  bumpReconnect: () => void;
  resetReconnect: () => void;
}

// Simple sliding-window percentile
const windowSize = 40;
const samples: number[] = [];

function push(ms: number): LatencySample {
  samples.push(ms);
  if (samples.length > windowSize) samples.shift();
  const sorted = [...samples].sort((a, b) => a - b);
  const p = (q: number) => sorted[Math.min(sorted.length - 1, Math.floor(q * sorted.length))];
  return { last: ms, p50: Math.round(p(0.5)), p95: Math.round(p(0.95)) };
}

export const useConnectionStore = create<ConnectionState>((set) => ({
  command: "DOWN",
  video: "DOWN",
  turn: "DOWN",
  latency: { last: 0, p50: 0, p95: 0 },
  iceCandidateType: "unknown",
  reconnectAttempts: 0,

  setCommand: (s) => set({ command: s }),
  setVideo: (s) => set({ video: s }),
  setTurn: (s) => set({ turn: s }),
  recordLatency: (ms) => set({ latency: push(ms) }),
  setIceCandidateType: (t) => set({ iceCandidateType: t }),
  bumpReconnect: () => set((s) => ({ reconnectAttempts: s.reconnectAttempts + 1 })),
  resetReconnect: () => set({ reconnectAttempts: 0 }),
}));
