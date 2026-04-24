import { useRef, useState } from "react";
import { controlSocket } from "../../../services/ControlSocketService";
import { selectLatest, useTelemetryStore } from "../../../stores/telemetryStore";

export function PanTiltPad() {
  const snap = useTelemetryStore(selectLatest);
  const [pan, setPan] = useState(90);
  const [tilt, setTilt] = useState(90);

  const sendThrottleRef = useRef(0);

  const emit = (p: number, t: number) => {
    const now = performance.now();
    if (now - sendThrottleRef.current < 80) return;
    sendThrottleRef.current = now;
    controlSocket.sendServo({ pan: p, tilt: t });
  };

  const onChangePan = (v: number) => {
    setPan(v);
    emit(v, tilt);
  };
  const onChangeTilt = (v: number) => {
    setTilt(v);
    emit(pan, v);
  };

  const reset = () => {
    setPan(90); setTilt(90);
    controlSocket.sendServo({ pan: 90, tilt: 90 });
  };

  const reportedPan = snap?.pan_deg ?? pan;
  const reportedTilt = snap?.tilt_deg ?? tilt;

  return (
    <div className="rounded border border-rule bg-panel p-4 shadow-panel">
      <div className="flex items-center justify-between mb-3">
        <div className="bracket-label">Camera · pan · tilt</div>
        <button
          onClick={reset}
          className="num text-[10px] text-mute hover:text-bone border border-rule rounded px-2 py-0.5"
        >
          centre
        </button>
      </div>

      <div className="space-y-3">
        <div>
          <div className="flex justify-between items-center mb-1">
            <span className="bracket-label">Pan</span>
            <span className="num text-xs text-dust">{pan}° · rpt {reportedPan}°</span>
          </div>
          <input
            type="range" min={0} max={180} step={1} value={pan}
            onChange={(e) => onChangePan(parseInt(e.target.value))}
            className="w-full accent-ice"
          />
        </div>

        <div>
          <div className="flex justify-between items-center mb-1">
            <span className="bracket-label">Tilt</span>
            <span className="num text-xs text-dust">{tilt}° · rpt {reportedTilt}°</span>
          </div>
          <input
            type="range" min={0} max={180} step={1} value={tilt}
            onChange={(e) => onChangeTilt(parseInt(e.target.value))}
            className="w-full accent-ice"
          />
        </div>
      </div>
    </div>
  );
}
