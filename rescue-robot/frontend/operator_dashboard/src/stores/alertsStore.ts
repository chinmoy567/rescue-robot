import { create } from "zustand";
import { AlertMessage } from "../types/telemetry";

interface ActiveAlert extends AlertMessage {
  acknowledged: boolean;
}

interface AlertsState {
  active: ActiveAlert[];

  add: (a: AlertMessage) => void;
  clearSensor: (sensor: string) => void;
  acknowledge: (id: string) => void;

  hasCritical: () => boolean;
}

export const useAlertsStore = create<AlertsState>((set, get) => ({
  active: [],

  add: (a) =>
    set((s) => {
      // Replace any existing alert for the same sensor with the new one
      const filtered = s.active.filter((x) => x.sensor !== a.sensor);
      return { active: [...filtered, { ...a, acknowledged: false }] };
    }),

  clearSensor: (sensor) =>
    set((s) => ({ active: s.active.filter((x) => x.sensor !== sensor) })),

  acknowledge: (id) =>
    set((s) => ({
      active: s.active.map((x) =>
        x.alert_id === id ? { ...x, acknowledged: true } : x
      ),
    })),

  hasCritical: () => get().active.some((x) => x.severity === "critical"),
}));
