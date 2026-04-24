import { useEffect, useMemo, useRef } from "react";
import L from "leaflet";
import { selectGpsTrack, selectLatest, useTelemetryStore } from "../../stores/telemetryStore";

export function MapPane() {
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<L.Map | null>(null);
  const polyRef = useRef<L.Polyline | null>(null);
  const markerRef = useRef<L.CircleMarker | null>(null);

  const track = useTelemetryStore(selectGpsTrack);
  const snap = useTelemetryStore(selectLatest);

  // Initialise map once
  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const m = L.map(containerRef.current, {
      zoomControl: false,
      attributionControl: true,
    }).setView([23.5149, 91.1959], 14);

    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "© OpenStreetMap",
      maxZoom: 19,
    }).addTo(m);

    const poly = L.polyline([], {
      color: "#FF6B35",
      weight: 2.5,
      opacity: 0.9,
    }).addTo(m);

    const marker = L.circleMarker([23.5149, 91.1959], {
      radius: 6,
      color: "#E8E2D3",
      fillColor: "#E8E2D3",
      fillOpacity: 0.9,
      weight: 2,
    }).addTo(m);

    mapRef.current = m;
    polyRef.current = poly;
    markerRef.current = marker;

    L.control.zoom({ position: "bottomleft" }).addTo(m);

    return () => {
      m.remove();
      mapRef.current = null;
      polyRef.current = null;
      markerRef.current = null;
    };
  }, []);

  // Update track
  useEffect(() => {
    if (polyRef.current) polyRef.current.setLatLngs(track as any);
  }, [track]);

  // Update marker + centre on first fix
  useEffect(() => {
    if (!snap || snap.lat === null || snap.lon === null || snap.gps_fix === 0) return;
    const latlng: [number, number] = [snap.lat, snap.lon];
    markerRef.current?.setLatLng(latlng);
    if (track.length <= 1) {
      mapRef.current?.setView(latlng, 17);
    }
  }, [snap, track.length]);

  const metaText = useMemo(() => {
    if (!snap || snap.gps_fix === 0) return "no fix";
    return `${snap.gps_sats} sats · fix ${snap.gps_fix}`;
  }, [snap]);

  return (
    <div className="relative h-full rounded border border-rule overflow-hidden shadow-panel bg-panel">
      <div ref={containerRef} className="absolute inset-0" />
      <div className="absolute top-3 left-3 z-[500] bracket-label bg-ink/70 backdrop-blur-sm px-2 py-1 rounded">
        Path · live
      </div>
      <div className="absolute top-3 right-3 z-[500] bracket-label bg-ink/70 backdrop-blur-sm px-2 py-1 rounded">
        {metaText}
      </div>
    </div>
  );
}
