import { useState } from "react";
import { isMotorEnabled, maxSpeedForState, useMissionState } from "../../../selectors/missionState";
import { controlSocket } from "../../../services/ControlSocketService";
import { MotorDirection } from "../../../types/command";

function DirButton({
  label, dir, className, disabled,
}: {
  label: string;
  dir: MotorDirection;
  className?: string;
  disabled: boolean;
}) {
  return (
    <button
      disabled={disabled}
      onMouseDown={() => controlSocket.sendMotor({ direction: dir, speed: 200 })}
      onMouseUp={() => controlSocket.sendMotor({ direction: "stop", speed: 0 })}
      onMouseLeave={() => controlSocket.sendMotor({ direction: "stop", speed: 0 })}
      onTouchStart={(e) => { e.preventDefault(); controlSocket.sendMotor({ direction: dir, speed: 200 }); }}
      onTouchEnd={() => controlSocket.sendMotor({ direction: "stop", speed: 0 })}
      className={`
        h-14 rounded border font-mono text-sm transition-colors select-none
        ${disabled
          ? "border-rule bg-panel text-mute cursor-not-allowed"
          : "border-rule bg-panel text-bone hover:border-bone hover:bg-panelHi active:bg-[#2A3038] active:border-ember active:text-ember"}
        ${className ?? ""}
      `}
    >
      {label}
    </button>
  );
}

export function MotorPad() {
  const mission = useMissionState();
  const disabled = !isMotorEnabled(mission);
  const [speed, setSpeed] = useState(200);

  const maxSpeed = maxSpeedForState(mission);
  const effectiveSpeed = Math.min(speed, maxSpeed);

  const tap = (dir: MotorDirection) => {
    if (disabled) return;
    controlSocket.sendMotor({ direction: dir, speed: dir === "stop" ? 0 : effectiveSpeed });
  };

  return (
    <div className="rounded border border-rule bg-panel p-4 shadow-panel">
      <div className="flex items-center justify-between mb-3">
        <div className="bracket-label">Motion · manual</div>
        <div className="num text-[10px] text-mute">
          cap {maxSpeed} · send {effectiveSpeed}
        </div>
      </div>

      {/* Cross pad */}
      <div className="grid grid-cols-3 grid-rows-3 gap-1.5">
        <div />
        <DirButton label="FWD" dir="forward" disabled={disabled} />
        <div />

        <DirButton label="LEFT" dir="left" disabled={disabled} />
        <button
          disabled={disabled}
          onClick={() => tap("stop")}
          className={`
            h-14 rounded border font-mono text-sm tracking-widest transition-colors
            ${disabled
              ? "border-rule bg-panel text-mute cursor-not-allowed"
              : "border-ember/60 bg-[#1F1212] text-ember hover:bg-[#2A1515]"}
          `}
        >
          STOP
        </button>
        <DirButton label="RIGHT" dir="right" disabled={disabled} />

        <div />
        <DirButton label="REV" dir="backward" disabled={disabled} />
        <div />
      </div>

      {/* Speed slider */}
      <div className="mt-4">
        <div className="flex justify-between items-center mb-1.5">
          <span className="bracket-label">Speed</span>
          <span className="num text-xs text-dust">{effectiveSpeed} / 255</span>
        </div>
        <input
          type="range"
          min={0}
          max={255}
          step={5}
          value={speed}
          onChange={(e) => setSpeed(parseInt(e.target.value))}
          disabled={disabled}
          className="w-full accent-ember"
        />
      </div>

      {/* E-stop */}
      <button
        onClick={() => controlSocket.sendEstop()}
        className="mt-4 w-full h-11 rounded border border-ember bg-[#2A0F10] text-ember font-mono text-xs tracking-[0.25em] hover:bg-ember hover:text-ink transition-colors"
      >
        ◆ EMERGENCY STOP
      </button>

      <div className="mt-3 bracket-label text-center">
        keyboard · wasd · arrows · space=e-stop
      </div>
    </div>
  );
}
