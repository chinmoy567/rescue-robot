import { selectLatest, useTelemetryStore } from "../../stores/telemetryStore";

type Tone = "normal" | "warn" | "crit" | "mute";

function SensorCard({
  label, value, unit, tone = "normal", trail,
}: {
  label: string;
  value: string | number;
  unit?: string;
  tone?: Tone;
  trail?: string;
}) {
  const toneRing = {
    normal: "border-rule",
    warn: "border-amber/60 shadow-[0_0_0_1px_rgba(244,165,35,0.3)_inset]",
    crit: "border-ember/70 shadow-[0_0_0_1px_rgba(255,107,53,0.4)_inset]",
    mute: "border-rule opacity-60",
  }[tone];

  const valueColor = {
    normal: "text-bone",
    warn: "text-amber",
    crit: "text-ember",
    mute: "text-mute",
  }[tone];

  return (
    <div className={`rounded border ${toneRing} bg-panel px-4 py-3 shadow-panel transition-colors`}>
      <div className="bracket-label">{label}</div>
      <div className="mt-2 flex items-baseline gap-1.5">
        <span className={`num text-2xl font-semibold ${valueColor}`}>{value}</span>
        {unit && <span className="num text-xs text-mute">{unit}</span>}
      </div>
      {trail && <div className="mt-1 text-[10px] text-mute font-mono">{trail}</div>}
    </div>
  );
}

export function SensorGrid() {
  const snap = useTelemetryStore(selectLatest);

  if (!snap) {
    return (
      <div className="grid grid-cols-3 gap-3">
        {Array.from({ length: 6 }).map((_, i) => (
          <SensorCard key={i} label="—" value="—" tone="mute" />
        ))}
      </div>
    );
  }

  const gasTone: Tone = snap.gas_raw >= 600 ? "crit" : snap.gas_raw >= 300 ? "warn" : "normal";
  const distTone: Tone =
    snap.distance_cm < 20 ? "crit" :
    snap.distance_cm < 50 ? "warn" : "normal";
  const tempTone: Tone = snap.temperature_c >= 55 ? "crit" : snap.temperature_c >= 45 ? "warn" : "normal";

  return (
    <div className="grid grid-cols-3 gap-3">
      <SensorCard
        label="Distance · ultrasonic"
        value={snap.distance_cm}
        unit="cm"
        tone={distTone}
        trail={snap.distance_cm < 20 ? "obstacle gate engaged" : "clear"}
      />
      <SensorCard
        label="H₂S · mq-136"
        value={snap.gas_raw}
        unit="adc"
        tone={gasTone}
        trail={gasTone === "normal" ? "safe" : gasTone === "warn" ? "elevated" : "dangerous"}
      />
      <SensorCard
        label="Temperature · dht-11"
        value={snap.temperature_c.toFixed(1)}
        unit="°C"
        tone={tempTone}
      />
      <SensorCard
        label="Humidity · dht-11"
        value={snap.humidity_pct}
        unit="%"
        trail={snap.humidity_pct > 90 ? "condensation risk" : undefined}
      />
      <SensorCard
        label="Motion · pir"
        value={snap.pir ? "DETECTED" : "none"}
        tone={snap.pir ? "warn" : "normal"}
        trail={snap.pir ? "possible victim" : "standby"}
      />
      <SensorCard
        label="GPS · fix"
        value={snap.gps_fix > 0 ? `${snap.gps_sats} sats` : "no fix"}
        tone={snap.gps_fix === 0 ? "mute" : "normal"}
        trail={
          snap.lat !== null && snap.lon !== null
            ? `${snap.lat.toFixed(4)}, ${snap.lon.toFixed(4)}`
            : "waiting"
        }
      />
    </div>
  );
}
