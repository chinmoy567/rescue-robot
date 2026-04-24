export type TransportState = "UP" | "DEGRADED" | "DOWN";

export type MissionState = "BOOTING" | "READY" | "DRIVING" | "DRIVING_LIMITED" | "STOP";

export interface IceConfig {
  ice_servers: Array<{
    urls: string[];
    username?: string;
    credential?: string;
  }>;
  ice_transport_policy: "relay" | "all";
  expires_at: number;   // unix seconds
}

export interface LatencySample {
  last: number;
  p50: number;
  p95: number;
}

export type IceCandidateType = "host" | "srflx" | "relay" | "prflx" | "unknown";
