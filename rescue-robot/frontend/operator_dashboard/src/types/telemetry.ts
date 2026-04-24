// Must match the JSON emitted by P1's telemetry_broadcaster.

export interface Snapshot {
  server_ts: number;

  // Motors + servos
  motor_left_dir: number;
  motor_left_pwm: number;
  motor_right_dir: number;
  motor_right_pwm: number;
  pan_deg: number;
  tilt_deg: number;
  armed: number;
  fw_state: number;

  // Environmental
  distance_cm: number;
  pir: number;
  temperature_c: number;
  humidity_pct: number;
  gas_raw: number;
  ir_left: number;
  ir_right: number;
  arduino_millis: number;

  // GPS
  lat: number | null;
  lon: number | null;
  gps_fix: number;
  gps_sats: number;

  // TURN
  turn_primary_reachable: boolean;
  turn_backup_reachable: boolean;
  turn_endpoint_in_use: "primary" | "backup" | "none";

  clients_connected: number;
  last_telem_age_ms: number;
}

export type TelemetryMessage = { type: "telemetry" } & Snapshot;

export interface BufferedTelemetryMessage {
  type: "buffered_telemetry";
  snapshots: Snapshot[];
  gap_start: number | null;
  gap_end: number | null;
}

export interface AlertMessage {
  type: "alert";
  alert_id: string;
  severity: "warning" | "critical";
  sensor: string;
  value: number;
  threshold: number;
  message: string;
  ts: number;
}

export interface AlertClearMessage {
  type: "alert_clear";
  sensor: string;
  ts: number;
}

export interface CommandRejectedMessage {
  type: "command_rejected";
  reason: "grammar" | "rate_limit" | "obstacle" | "disarmed" | "unknown";
  detail?: Record<string, unknown>;
  original: Record<string, unknown>;
}

export type InboundMessage =
  | TelemetryMessage
  | BufferedTelemetryMessage
  | AlertMessage
  | AlertClearMessage
  | CommandRejectedMessage;
