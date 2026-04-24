export type MotorDirection = "forward" | "backward" | "left" | "right" | "stop";

export interface MotorIntent {
  direction: MotorDirection;
  speed: number;      // 0..255
}

export interface ServoIntent {
  pan: number;        // 0..180
  tilt: number;       // 0..180
}

export interface MotorOutboundMessage {
  type: "motor";
  direction: MotorDirection;
  speed: number;
  ts: number;
}

export interface ServoOutboundMessage {
  type: "servo";
  pan: number;
  tilt: number;
  ts: number;
}

export interface HeartbeatOutboundMessage {
  type: "heartbeat";
  ts: number;
}

export interface ResumeFromOutboundMessage {
  type: "resume_from";
  ts: number;
}

export interface EstopOutboundMessage {
  type: "estop";
  ts: number;
}

export interface AckAlertOutboundMessage {
  type: "ack_alert";
  alert_id: string;
}

export type OutboundMessage =
  | MotorOutboundMessage
  | ServoOutboundMessage
  | HeartbeatOutboundMessage
  | ResumeFromOutboundMessage
  | EstopOutboundMessage
  | AckAlertOutboundMessage;
