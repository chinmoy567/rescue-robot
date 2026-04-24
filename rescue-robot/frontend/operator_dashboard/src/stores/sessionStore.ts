import { create } from "zustand";
import { IceConfig } from "../types/connection";

interface SessionState {
  iceConfig: IceConfig | null;
  bootstrapped: boolean;
  operatorEmail: string | null;
  expiresAt: number | null;
  authError: string | null;

  setIceConfig: (cfg: IceConfig) => void;
  setBootstrapped: (b: boolean) => void;
  setOperatorEmail: (email: string) => void;
  setAuthError: (err: string | null) => void;
  reset: () => void;
}

export const useSessionStore = create<SessionState>((set) => ({
  iceConfig: null,
  bootstrapped: false,
  operatorEmail: null,
  expiresAt: null,
  authError: null,

  setIceConfig: (cfg) => set({ iceConfig: cfg, expiresAt: cfg.expires_at, authError: null }),
  setBootstrapped: (b) => set({ bootstrapped: b }),
  setOperatorEmail: (email) => set({ operatorEmail: email }),
  setAuthError: (err) => set({ authError: err }),
  reset: () => set({ iceConfig: null, bootstrapped: false, expiresAt: null, authError: null }),
}));
