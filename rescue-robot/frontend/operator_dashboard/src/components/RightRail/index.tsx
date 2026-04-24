import { ControlDock } from "./ControlDock";
import { TransportDetails } from "./TransportDetails";

export function RightRail() {
  return (
    <aside className="w-[340px] flex flex-col gap-3 p-4 overflow-y-auto no-scrollbar hairline-l bg-ink">
      <ControlDock />
      <TransportDetails />

      {/* Footer keybind reference */}
      <div className="mt-auto bracket-label text-center opacity-60">
        hold keys · 10 hz keep-alive · dead-man 2000 ms
      </div>
    </aside>
  );
}
