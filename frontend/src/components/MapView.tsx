import "leaflet/dist/leaflet.css";

import L from "leaflet";
import { useEffect } from "react";
import { Circle, MapContainer, Marker, Popup, TileLayer, useMap } from "react-leaflet";

export interface MapPoint {
  id: string;
  lat: number;
  lng: number;
  label: string;
  /** Approximate points are drawn as a ~1 km circle instead of a pin. */
  approximate?: boolean;
  tone?: "primary" | "accent" | "muted";
  href?: string;
}

const COLORS = { primary: "#14532d", accent: "#65a30d", muted: "#78716c" };

const pin = (tone: keyof typeof COLORS) =>
  L.divIcon({
    className: "",
    html: `<div style="width:24px;height:24px;border-radius:50% 50% 50% 0;background:${COLORS[tone]};transform:rotate(-45deg);border:2px solid #fff;box-shadow:0 1px 4px rgb(0 0 0/.4)"></div>`,
    iconSize: [24, 24],
    iconAnchor: [12, 24],
    popupAnchor: [0, -22],
  });

function FitBounds({ points, origin }: { points: MapPoint[]; origin?: [number, number] }) {
  const map = useMap();
  useEffect(() => {
    const coords: [number, number][] = points.map((p) => [p.lat, p.lng]);
    if (origin) coords.push(origin);
    if (coords.length === 1) map.setView(coords[0], 14);
    else if (coords.length > 1) map.fitBounds(L.latLngBounds(coords), { padding: [30, 30], maxZoom: 15 });
  }, [points, origin, map]);
  return null;
}

export function MapView({
  points,
  origin,
  originLabel = "You",
  className = "h-72",
}: {
  points: MapPoint[];
  origin?: [number, number];
  originLabel?: string;
  className?: string;
}) {
  const start: [number, number] = origin ?? (points[0] ? [points[0].lat, points[0].lng] : [20.5937, 78.9629]);
  return (
    <div className={`overflow-hidden rounded-lg border ${className}`}>
      <MapContainer center={start} zoom={12} className="size-full" scrollWheelZoom={false}>
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        <FitBounds points={points} origin={origin} />
        {origin && (
          <Marker position={origin} icon={pin("muted")}>
            <Popup>{originLabel}</Popup>
          </Marker>
        )}
        {points.map((p) =>
          p.approximate ? (
            <Circle key={p.id} center={[p.lat, p.lng]} radius={700} pathOptions={{ color: COLORS[p.tone ?? "primary"], weight: 2, fillOpacity: 0.15 }}>
              <Popup>
                {p.href ? <a href={p.href}>{p.label}</a> : p.label}
                <br />
                <span style={{ fontSize: 11 }}>Approximate area</span>
              </Popup>
            </Circle>
          ) : (
            <Marker key={p.id} position={[p.lat, p.lng]} icon={pin(p.tone ?? "primary")}>
              <Popup>{p.href ? <a href={p.href}>{p.label}</a> : p.label}</Popup>
            </Marker>
          ),
        )}
      </MapContainer>
    </div>
  );
}
