import { useAlertsStore } from "../stores/alertsStore";
import { useConnectionStore } from "../stores/connectionStore";
import { useTelemetryStore } from "../stores/telemetryStore";
import { MotorIntent, OutboundMessage, ServoIntent } from "../types/command";
import {
  AlertClearMessage,
  AlertMessage,
  BufferedTelemetryMessage,
  CommandRejectedMessage,
  InboundMessage,
  TelemetryMessage,
} from "../types/telemetry";
import { wsUrl } from "./api";

const RECONNECT_MIN_MS = 500;
const RECONNECT_MAX_MS = 8000;
const MOTOR_MIN_INTERVAL_MS = 50;     // 20 Hz cap
const STALE_DEGRADED_MS = 1500;
const STALE_DOWN_MS = 3000;

export class ControlSocketService {
  private ws: WebSocket | null = null;
  private reconnectMs = RECONNECT_MIN_MS;
  private lastFramePerfTs = 0;
  private lastMotorSendPerfTs = 0;
  private lastMotorIntent: MotorIntent | null = null;
  private staleCheckInterval: number | null = null;
  private closedByUs = false;

  connect(): void {
    this.closedByUs = false;
    try {
      this.ws = new WebSocket(wsUrl("/control/ws"));
    } catch (e) {
      this.scheduleReconnect();
      return;
    }

    this.ws.onopen = () => {
      this.reconnectMs = RECONNECT_MIN_MS;
      useConnectionStore.getState().setCommand("UP");
      useConnectionStore.getState().resetReconnect();

      // Request buffered telemetry since last seen snapshot
      const lastTs = useTelemetryStore.getState().lastServerTs;
      if (lastTs > 0) {
        this.send({ type: "resume_from", ts: lastTs });
      }
    };

    this.ws.onmessage = (ev) => {
      this.lastFramePerfTs = performance.now();
      try {
        const msg: InboundMessage = JSON.parse(ev.data);
        this.dispatch(msg);
      } catch {
        // ignore malformed — never crash operator UI on wire junk
      }
    };

    this.ws.onclose = () => {
      useConnectionStore.getState().setCommand("DOWN");
      if (!this.closedByUs) {
        useConnectionStore.getState().bumpReconnect();
        this.scheduleReconnect();
      }
    };

    this.ws.onerror = () => {
      // Error handling happens via onclose; just log.
      // eslint-disable-next-line no-console
      console.warn("control socket error");
    };

    this.startStaleChecker();
  }

  disconnect(): void {
    this.closedByUs = true;
    if (this.staleCheckInterval !== null) {
      clearInterval(this.staleCheckInterval);
      this.staleCheckInterval = null;
    }
    this.ws?.close();
    this.ws = null;
  }

  private scheduleReconnect(): void {
    const delay = this.reconnectMs;
    this.reconnectMs = Math.min(this.reconnectMs * 2, RECONNECT_MAX_MS);
    setTimeout(() => this.connect(), delay);
  }

  private startStaleChecker(): void {
    if (this.staleCheckInterval !== null) return;
    this.staleCheckInterval = window.setInterval(() => {
      if (!this.ws || this.ws.readyState !== WebSocket.OPEN) return;
      const age = performance.now() - this.lastFramePerfTs;
      if (age > STALE_DOWN_MS) {
        useTelemetryStore.getState().setStale(true);
        useConnectionStore.getState().setCommand("DEGRADED");
      } else if (age > STALE_DEGRADED_MS) {
        useConnectionStore.getState().setCommand("DEGRADED");
      } else {
        useTelemetryStore.getState().setStale(false);
        useConnectionStore.getState().setCommand("UP");
      }
    }, 500) as unknown as number;
  }

  // -----------------------------------------------------------------
  // Outbound API
  // -----------------------------------------------------------------
  send(msg: OutboundMessage): void {
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN) return;
    this.ws.send(JSON.stringify(msg));
  }

  sendMotor(intent: MotorIntent): void {
    const now = performance.now();
    // Stop always passes
    if (intent.direction !== "stop") {
      // Coalesce duplicate intent inside min interval
      if (
        this.lastMotorIntent &&
        this.lastMotorIntent.direction === intent.direction &&
        this.lastMotorIntent.speed === intent.speed &&
        now - this.lastMotorSendPerfTs < MOTOR_MIN_INTERVAL_MS
      ) {
        return;
      }
      if (now - this.lastMotorSendPerfTs < MOTOR_MIN_INTERVAL_MS) {
        return;
      }
    }
    this.lastMotorSendPerfTs = now;
    this.lastMotorIntent = intent;
    this.send({
      type: "motor",
      direction: intent.direction,
      speed: intent.speed,
      ts: Date.now() / 1000,
    });
  }

  sendServo(intent: ServoIntent): void {
    this.send({
      type: "servo",
      pan: intent.pan,
      tilt: intent.tilt,
      ts: Date.now() / 1000,
    });
  }

  sendEstop(): void {
    this.send({ type: "estop", ts: Date.now() / 1000 });
  }

  sendHeartbeat(): void {
    this.send({ type: "heartbeat", ts: Date.now() / 1000 });
  }

  ackAlert(alertId: string): void {
    this.send({ type: "ack_alert", alert_id: alertId });
  }

  // -----------------------------------------------------------------
  // Inbound dispatch
  // -----------------------------------------------------------------
  private dispatch(msg: InboundMessage): void {
    switch (msg.type) {
      case "telemetry":
        this.onTelemetry(msg);
        break;
      case "buffered_telemetry":
        this.onBuffered(msg);
        break;
      case "alert":
        this.onAlert(msg);
        break;
      case "alert_clear":
        this.onAlertClear(msg);
        break;
      case "command_rejected":
        this.onRejected(msg);
        break;
    }
  }

  private onTelemetry(msg: TelemetryMessage): void {
    // Strip the `type` so we store a plain Snapshot
    const { type: _t, ...snap } = msg;
    useTelemetryStore.getState().append(snap);

    // Track TURN reachability as a connection-store side effect
    const conn = useConnectionStore.getState();
    if (snap.turn_primary_reachable || snap.turn_backup_reachable) {
      conn.setTurn("UP");
    } else {
      conn.setTurn("DOWN");
    }

    // Rough one-way latency using server_ts — optimistic; clock skew lives here
    const oneWayMs = Math.max(0, Date.now() - snap.server_ts * 1000);
    conn.recordLatency(oneWayMs);
  }

  private onBuffered(msg: BufferedTelemetryMessage): void {
    const snaps = msg.snapshots.map((s) => {
      // These already match Snapshot; strip if "type" slipped in
      const { type: _t, ...rest } = s as any;
      return rest;
    });
    useTelemetryStore.getState().ingestBuffered(snaps);
  }

  private onAlert(msg: AlertMessage): void {
    useAlertsStore.getState().add(msg);
  }

  private onAlertClear(msg: AlertClearMessage): void {
    useAlertsStore.getState().clearSensor(msg.sensor);
  }

  private onRejected(msg: CommandRejectedMessage): void {
    // Surface as a transient warning alert. No UUID needed; clear on next tick.
    useAlertsStore.getState().add({
      type: "alert",
      alert_id: `rejected-${Date.now()}`,
      severity: "warning",
      sensor: "command",
      value: 0,
      threshold: 0,
      message: `Command rejected: ${msg.reason}`,
      ts: Date.now() / 1000,
    });
  }
}

export const controlSocket = new ControlSocketService();
