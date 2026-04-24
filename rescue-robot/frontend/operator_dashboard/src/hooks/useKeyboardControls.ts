import { useEffect } from "react";
import { isMotorEnabled, maxSpeedForState, useMissionState } from "../selectors/missionState";
import { controlSocket } from "../services/ControlSocketService";
import { MotorDirection } from "../types/command";

const KEY_MAP: Record<string, MotorDirection> = {
  w: "forward",         ArrowUp: "forward",
  s: "backward",        ArrowDown: "backward",
  a: "left",            ArrowLeft: "left",
  d: "right",           ArrowRight: "right",
};

/**
 * Keyboard driving.
 *
 * Behaviour:
 *   - While a direction key is held, we re-send the motor command at 10 Hz.
 *     That cadence doubles as the dead-man keep-alive: even if the operator
 *     never releases the key, P1 is getting regular frames, so the Arduino
 *     dead-man stays fresh.
 *   - When all keys are released, we send a single "stop" command.
 *   - We never send if motion is disabled (STOP state, BOOTING).
 *   - Space bar triggers E-stop.
 */
export function useKeyboardControls(): void {
  const mission = useMissionState();

  useEffect(() => {
    const pressed = new Set<string>();

    const tick = () => {
      if (!isMotorEnabled(mission)) return;
      if (pressed.size === 0) {
        controlSocket.sendMotor({ direction: "stop", speed: 0 });
        return;
      }
      const dir = KEY_MAP[[...pressed][0]];
      if (!dir) return;
      controlSocket.sendMotor({ direction: dir, speed: maxSpeedForState(mission) });
    };

    const interval = window.setInterval(tick, 100);  // 10 Hz

    const onDown = (e: KeyboardEvent) => {
      if (e.code === "Space") {
        e.preventDefault();
        controlSocket.sendEstop();
        return;
      }
      if (KEY_MAP[e.key]) {
        if (!pressed.has(e.key)) pressed.add(e.key);
        e.preventDefault();
      }
    };

    const onUp = (e: KeyboardEvent) => {
      if (KEY_MAP[e.key]) {
        pressed.delete(e.key);
        if (pressed.size === 0) {
          controlSocket.sendMotor({ direction: "stop", speed: 0 });
        }
      }
    };

    const onBlur = () => {
      pressed.clear();
      controlSocket.sendMotor({ direction: "stop", speed: 0 });
    };

    window.addEventListener("keydown", onDown);
    window.addEventListener("keyup", onUp);
    window.addEventListener("blur", onBlur);

    return () => {
      clearInterval(interval);
      window.removeEventListener("keydown", onDown);
      window.removeEventListener("keyup", onUp);
      window.removeEventListener("blur", onBlur);
    };
  }, [mission]);
}
