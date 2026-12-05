import "leaflet/dist/leaflet.css";

import L from "leaflet";
import { useEffect } from "react";
import { Circle, MapContainer, Marker, Popup, TileLayer, useMap } from "react-leaflet";
import { Link } from "react-router-dom";

export type MapTone = "primary" | "accent" | "muted" | "food" | "ewaste" | "ngo" | "recycler";

export interface MapPoint {
  id: string;
  lat: number;
  lng: number;
  label: string;
  subtitle?: string;
  imageUrl?: string | null;
  /** Approximate points are drawn as a ~1 km circle instead of a pin. */
  approximate?: boolean;
  tone?: MapTone;
  href?: string | null;
}

export const MAP_COLORS: Record<MapTone, string> = {
  primary: "#14532d",
  accent: "#65a30d",
  muted: "#78716c",
  food: "#1f6b3a",
  ewaste: "#f47230",
  ngo: "#257de0",
  recycler: "#8b5cf6",
};

const pin = (tone: MapTone) =>
  L.divIcon({
    className: "",
    html: `<div style="width:26px;height:26px;border-radius:50% 50% 50% 0;background:${MAP_COLORS[tone]};transform:rotate(-45deg);border:2px solid #fff;box-shadow:0 2px 6px rgb(0 0 0/.35)"></div>`,
    iconSize: [26, 26],
    iconAnchor: [13, 26],
    popupAnchor: [0, -24],
  });

function FitBounds({ points, origin }: { points: MapPoint[]; origin?: [number, number] }) {
  const map = useMap();
  useEffect(() => {
    const coords: [number, number][] = points.map((p) => [p.lat, p.lng]);
    if (origin) coords.push(origin);
    if (coords.length === 1) map.setView(coords[0], 14);
    else if (coords.length > 1) map.fitBounds(L.latLngBounds(coords), { padding: [36, 36], maxZoom: 15 });
  }, [points, origin, map]);
  return null;
}

function PopupBody({ p }: { p: MapPoint }) {
  return (
    <div style={{ width: 190 }}>
      {p.imageUrl && <img src={p.imageUrl} alt="" style={{ width: "100%", height: 96, objectFit: "cover", borderRadius: 6, marginBottom: 6 }} />}
      <strong style={{ display: "block", fontSize: 13 }}>{p.label}</strong>
      {p.subtitle && <span style={{ display: "block", fontSize: 12, color: "#5d625e", marginTop: 2 }}>{p.subtitle}</span>}
      {p.approximate && <span style={{ display: "block", fontSize: 11, color: "#78716c", marginTop: 2 }}>Approximate area</span>}
      {p.href && <Link to={p.href} style={{ display: "inline-block", marginTop: 6, fontSize: 12, color: "#14532d", fontWeight: 600 }}>Open →</Link>}
    </div>
  );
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
    <div className={`relative isolate z-0 overflow-hidden rounded-xl border ${className}`}>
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
            <Circle key={p.id} center={[p.lat, p.lng]} radius={700}
              pathOptions={{ color: MAP_COLORS[p.tone ?? "primary"], weight: 2, fillOpacity: 0.18 }}>
              <Popup><PopupBody p={p} /></Popup>
            </Circle>
          ) : (
            <Marker key={p.id} position={[p.lat, p.lng]} icon={pin(p.tone ?? "primary")}>
              <Popup><PopupBody p={p} /></Popup>
            </Marker>
          ),
        )}
      </MapContainer>
    </div>
  );
}
