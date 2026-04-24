import { useSessionStore } from "../stores/sessionStore";
import { IceConfig } from "../types/connection";
import { apiUrl } from "./api";

export class IceConfigService {
  private refetchTimer: number | null = null;

  async bootstrap(): Promise<IceConfig> {
    const resp = await fetch(apiUrl("/api/ice-config"), {
      credentials: "include",    // forward the Cloudflare Access cookie
      cache: "no-store",
    });

    if (resp.status === 401) {
      useSessionStore.getState().setAuthError("authentication_required");
      throw new Error("auth_required");
    }
    if (resp.status === 429) {
      useSessionStore.getState().setAuthError("rate_limited");
      throw new Error("rate_limited");
    }
    if (!resp.ok) {
      throw new Error(`ice_config_${resp.status}`);
    }

    const cfg = (await resp.json()) as IceConfig;
    useSessionStore.getState().setIceConfig(cfg);
    useSessionStore.getState().setBootstrapped(true);
    this.scheduleRefetch(cfg);
    return cfg;
  }

  private scheduleRefetch(cfg: IceConfig): void {
    if (this.refetchTimer !== null) clearTimeout(this.refetchTimer);
    const refetchAt = cfg.expires_at * 1000 - 5 * 60 * 1000;  // 5 min before
    const delayMs = Math.max(30_000, refetchAt - Date.now());
    this.refetchTimer = window.setTimeout(() => this.bootstrap().catch(() => {}), delayMs);
  }

  destroy(): void {
    if (this.refetchTimer !== null) {
      clearTimeout(this.refetchTimer);
      this.refetchTimer = null;
    }
  }
}

export const iceConfigService = new IceConfigService();
