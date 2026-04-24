import { VideoPanel } from "./VideoPanel";
import { SensorGrid } from "./SensorGrid";
import { AlertBanner } from "./AlertBanner";
import { MapPane } from "./MapPane";

export function MainSurface() {
  return (
    <div className="flex-1 flex flex-col gap-3 p-4 overflow-hidden">
      <AlertBanner />

      {/* Top: video fills most vertical space */}
      <div className="flex-[3] flex flex-col min-h-0">
        <VideoPanel />
      </div>

      {/* Bottom row: sensors + map side by side */}
      <div className="flex-1 min-h-0 grid grid-cols-5 gap-3">
        <div className="col-span-3">
          <SensorGrid />
        </div>
        <div className="col-span-2">
          <MapPane />
        </div>
      </div>
    </div>
  );
}
