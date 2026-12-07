import "leaflet/dist/leaflet.css";

import L from "leaflet";
import { postalCodeError } from "@/utils/validation";
import { Crosshair, Loader2, MapPin, Search } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { MapContainer, Marker, TileLayer, useMap, useMapEvents } from "react-leaflet";

import { Button } from "@/components/ui/button";
import { Input, Label } from "@/components/ui/input";
import { api, errorCode, errorMessage } from "@/services/api";
import type { LocationValue } from "@/types/auth";

interface GeoResult extends LocationValue {
  display_name: string;
}

export type LocationDraft = Omit<LocationValue, "latitude" | "longitude"> & {
  latitude: number | null;
  longitude: number | null;
};

export const EMPTY_LOCATION: LocationDraft = {
  address_line: "",
  city: "",
  region: null,
  postal_code: null,
  country: "IN",
  latitude: null,
  longitude: null,
};

export type LocationErrors = Partial<Record<keyof LocationDraft | "pin", string>>;

export function validateLocation(v: LocationDraft): LocationErrors {
  const e: LocationErrors = {};
  if (!v.address_line.trim()) e.address_line = "Enter the street address.";
  if (!v.city.trim()) e.city = "Enter the city.";
  else if (/\d/.test(v.city)) e.city = "Enter the city name (no digits).";
  if (!/^[A-Za-z]{2}$/.test(v.country.trim())) e.country = "Use a 2-letter country code, e.g. IN.";
  else {
    const pc = postalCodeError(v.postal_code, v.country);
    if (pc) e.postal_code = pc;
  }
  if (v.latitude == null || v.longitude == null) e.pin = "Place the pin on the map (search, use your location, or click the map).";
  return e;
}

export function toLocation(v: LocationDraft): LocationValue {
  return {
    address_line: v.address_line.trim(),
    city: v.city.trim(),
    region: v.region?.trim() || null,
    postal_code: v.postal_code?.trim() || null,
    country: v.country.trim().toUpperCase(),
    latitude: v.latitude!,
    longitude: v.longitude!,
  };
}

// A CSS pin avoids Leaflet's default image icons, which bundlers break.
const pinIcon = L.divIcon({
  className: "",
  html: '<div style="width:28px;height:28px;border-radius:50% 50% 50% 0;background:#14532d;transform:rotate(-45deg);border:3px solid #bef264;box-shadow:0 2px 6px rgb(0 0 0/.35)"></div>',
  iconSize: [28, 28],
  iconAnchor: [14, 28],
});

function ClickToPlace({ onPlace }: { onPlace: (lat: number, lng: number) => void }) {
  useMapEvents({ click: (e) => onPlace(e.latlng.lat, e.latlng.lng) });
  return null;
}

function FollowPin({ lat, lng }: { lat: number | null; lng: number | null }) {
  const map = useMap();
  useEffect(() => {
    if (lat != null && lng != null) map.setView([lat, lng], Math.max(map.getZoom(), 15));
  }, [lat, lng, map]);
  return null;
}

const round = (n: number) => Math.round(n * 1e6) / 1e6;

export function LocationPicker({
  value,
  onChange,
  errors = {},
  idPrefix = "loc",
}: {
  value: LocationDraft;
  onChange: (v: LocationDraft) => void;
  errors?: LocationErrors;
  idPrefix?: string;
}) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<GeoResult[] | null>(null);
  const [busy, setBusy] = useState<"search" | "locate" | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const fill = (r: LocationValue) =>
    onChange({
      address_line: r.address_line || value.address_line,
      city: r.city || value.city,
      region: r.region ?? value.region,
      postal_code: r.postal_code ?? value.postal_code,
      country: r.country || value.country,
      latitude: r.latitude,
      longitude: r.longitude,
    });

  const geoError = (err: unknown) =>
    setNotice(
      errorCode(err) === "geocoding_unavailable"
        ? "Address search isn't available right now. Type your address below and click the map to place the pin."
        : errorMessage(err),
    );

  const search = async () => {
    if (query.trim().length < 3) return setNotice("Type at least 3 characters to search.");
    setBusy("search");
    setNotice(null);
    try {
      const { data } = await api.get<GeoResult[]>("/geo/search", {
        params: { q: query.trim(), country: /^[A-Za-z]{2}$/.test(value.country) ? value.country : undefined },
      });
      setResults(data);
      if (!data.length) setNotice("No matches. Try adding the city or area name.");
    } catch (err) {
      geoError(err);
    } finally {
      setBusy(null);
    }
  };

  const useMyLocation = () => {
    if (!("geolocation" in navigator)) return setNotice("Your browser can't share its location.");
    setBusy("locate");
    setNotice(null);
    navigator.geolocation.getCurrentPosition(
      async ({ coords }) => {
        const lat = round(coords.latitude);
        const lng = round(coords.longitude);
        onChange({ ...value, latitude: lat, longitude: lng });
        try {
          const { data } = await api.get<GeoResult | null>("/geo/reverse", { params: { lat, lon: lng } });
          if (data) fill({ ...data, latitude: lat, longitude: lng });
        } catch (err) {
          geoError(err);
        } finally {
          setBusy(null);
        }
      },
      () => {
        setBusy(null);
        setNotice("Couldn't get your location. Allow location access, or search for your address instead.");
      },
      { enableHighAccuracy: true, timeout: 10_000 },
    );
  };

  const center = useMemo<[number, number]>(
    () => (value.latitude != null && value.longitude != null ? [value.latitude, value.longitude] : [20.5937, 78.9629]),
    // Only the initial center matters; FollowPin handles later moves.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [],
  );

  const field = (key: keyof LocationDraft, label: string, autoComplete: string, placeholder?: string) => {
    const id = `${idPrefix}-${key}`;
    const err = errors[key];
    return (
      <div className="space-y-1.5">
        <Label htmlFor={id}>{label}</Label>
        <Input
          id={id}
          autoComplete={autoComplete}
          placeholder={placeholder}
          value={(value[key] as string | null) ?? ""}
          aria-invalid={err ? true : undefined}
          aria-describedby={err ? `${id}-error` : undefined}
          maxLength={key === "country" ? 2 : key === "postal_code" ? 10 : key === "address_line" ? 500 : 120}
          inputMode={key === "postal_code" && value.country.toUpperCase() === "IN" ? "numeric" : undefined}
          onChange={(e) => onChange({ ...value, [key]: e.target.value })}
        />
        {err && (
          <p id={`${id}-error`} className="text-sm text-destructive">
            {err}
          </p>
        )}
      </div>
    );
  };

  return (
    <div className="space-y-4">
      <div className="space-y-1.5">
        <Label htmlFor={`${idPrefix}-search`}>Find an address</Label>
        <div className="flex flex-col gap-2 sm:flex-row">
          <Input
            id={`${idPrefix}-search`}
            value={query}
            placeholder="e.g. 12 MG Road, Pune"
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                void search();
              }
            }}
          />
          <Button type="button" variant="outline" onClick={search} disabled={busy !== null}>
            {busy === "search" ? <Loader2 className="animate-spin" aria-hidden="true" /> : <Search aria-hidden="true" />}
            Search
          </Button>
          <Button type="button" variant="outline" onClick={useMyLocation} disabled={busy !== null}>
            {busy === "locate" ? <Loader2 className="animate-spin" aria-hidden="true" /> : <Crosshair aria-hidden="true" />}
            Use my location
          </Button>
        </div>
        {notice && <p className="text-sm text-muted-foreground" role="status">{notice}</p>}
        {results && results.length > 0 && (
          <ul className="divide-y rounded-md border bg-card" aria-label="Search results">
            {results.map((r) => (
              <li key={`${r.latitude},${r.longitude}`}>
                <button
                  type="button"
                  className="flex w-full items-start gap-2 px-3 py-2 text-left text-sm hover:bg-muted"
                  onClick={() => {
                    fill(r);
                    setResults(null);
                  }}
                >
                  <MapPin className="mt-0.5 size-4 shrink-0 text-forest-700" aria-hidden="true" />
                  {r.display_name}
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div>
        <div className="relative isolate z-0 h-64 overflow-hidden rounded-lg border sm:h-72">
          <MapContainer center={center} zoom={value.latitude != null ? 15 : 4} className="size-full" scrollWheelZoom={false}>
            <TileLayer
              attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
              url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
            />
            <ClickToPlace onPlace={(lat, lng) => onChange({ ...value, latitude: round(lat), longitude: round(lng) })} />
            <FollowPin lat={value.latitude} lng={value.longitude} />
            {value.latitude != null && value.longitude != null && (
              <Marker
                position={[value.latitude, value.longitude]}
                icon={pinIcon}
                draggable
                eventHandlers={{
                  dragend: (e) => {
                    const p = (e.target as L.Marker).getLatLng();
                    onChange({ ...value, latitude: round(p.lat), longitude: round(p.lng) });
                  },
                }}
              />
            )}
          </MapContainer>
        </div>
        <p className={errors.pin ? "mt-1.5 text-sm text-destructive" : "mt-1.5 text-xs text-muted-foreground"}>
          {errors.pin ??
            (value.latitude != null
              ? `Pin at ${value.latitude.toFixed(5)}, ${value.longitude!.toFixed(5)}. Drag it to the exact entrance if needed.`
              : "Click the map to place a pin.")}
        </p>
      </div>

      {field("address_line", "Street address", "street-address", "Building, street, area")}
      <div className="grid gap-4 sm:grid-cols-2">
        {field("city", "City", "address-level2")}
        {field("region", "State / region", "address-level1")}
        {field("postal_code", "Postal code", "postal-code")}
        {field("country", "Country code", "country", "IN")}
      </div>
    </div>
  );
}
