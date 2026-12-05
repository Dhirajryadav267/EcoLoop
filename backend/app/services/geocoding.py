"""Address lookup via OpenStreetMap Nominatim.

Usage-policy compliance (https://operations.osmfoundation.org/policies/nominatim/):
- only deliberate lookups (a "Search" button / "use my location"), never autocomplete;
- at most one request per second across every instance (database rate limit);
- an identifying User-Agent with contact details (NOMINATIM_USER_AGENT);
- results cached for 30 days;
- "© OpenStreetMap contributors" attribution shown wherever results appear.
"""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import timedelta
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import as_utc, utcnow
from app.models.organization import GeocodeCache
from app.services import rate_limit

logger = logging.getLogger(__name__)
CACHE_DAYS = 30


def _require_configured() -> None:
    if not get_settings().NOMINATIM_USER_AGENT:
        raise AppError(503, "geocoding_unavailable", "Address lookup is not available. Enter your address and place the pin on the map.")


def _address_parts(item: dict[str, Any]) -> dict[str, Any]:
    a = item.get("address") or {}
    street = " ".join(p for p in (a.get("house_number"), a.get("road")) if p)
    area = a.get("neighbourhood") or a.get("suburb")
    address_line = ", ".join(p for p in (street, area) if p) or item.get("display_name", "").split(",")[0]
    return {
        "display_name": item.get("display_name", ""),
        "latitude": float(item["lat"]),
        "longitude": float(item["lon"]),
        "address_line": address_line[:500],
        "city": (a.get("city") or a.get("town") or a.get("village") or a.get("municipality")
                 or a.get("county") or a.get("state_district") or "")[:120],
        "region": (a.get("state") or "")[:120] or None,
        "postal_code": (a.get("postcode") or "")[:20] or None,
        "country": (a.get("country_code") or "").upper()[:2],
    }


def _cached_call(db: Session, path: str, params: dict[str, Any]) -> Any:
    settings = get_settings()
    key = hashlib.sha256(f"{path}?{json.dumps(params, sort_keys=True)}".encode()).hexdigest()
    cached = db.get(GeocodeCache, key)
    if cached and as_utc(cached.created_at) > utcnow() - timedelta(days=CACHE_DAYS):
        return cached.response

    rate_limit.hit(db, "nominatim:global", limit=1, window_seconds=1)
    try:
        res = httpx.get(
            f"{settings.NOMINATIM_URL.rstrip('/')}/{path}",
            params={**params, "format": "jsonv2", "addressdetails": 1},
            headers={"User-Agent": settings.NOMINATIM_USER_AGENT, "Accept-Language": "en"},
            timeout=8,
        )
        res.raise_for_status()
        data = res.json()
    except (httpx.HTTPError, ValueError):
        logger.exception("Nominatim request failed", extra={"path": path})
        raise AppError(502, "geocoding_failed", "Address lookup failed. Try again, or place the pin on the map yourself.")

    if cached:
        cached.response, cached.created_at = data, utcnow()
    else:
        db.add(GeocodeCache(key=key, response=data))
    db.commit()
    return data


def search(db: Session, query: str, country: str | None) -> list[dict[str, Any]]:
    _require_configured()
    params: dict[str, Any] = {"q": " ".join(query.split()).lower(), "limit": 5}
    if country:
        params["countrycodes"] = country.lower()
    data = _cached_call(db, "search", params)
    return [_address_parts(item) for item in data if "lat" in item and "lon" in item]


def reverse(db: Session, latitude: float, longitude: float) -> dict[str, Any] | None:
    _require_configured()
    # ~11 m precision is plenty for an address and improves cache hits.
    data = _cached_call(db, "reverse", {"lat": round(latitude, 4), "lon": round(longitude, 4), "zoom": 18})
    if not isinstance(data, dict) or "lat" not in data:
        return None
    return _address_parts(data)
