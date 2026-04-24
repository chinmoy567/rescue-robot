import { AudioBar } from "./AudioBar";
import { MotorPad } from "./MotorPad";
import { PanTiltPad } from "./PanTiltPad";

export function ControlDock() {
  return (
    <div className="flex flex-col gap-3">
      <MotorPad />
      <PanTiltPad />
      <AudioBar />
    </div>
  );
}
