"""Pure logic: distance filtering and the cheapest-station comparison."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

EARTH_RADIUS_MILES = 3958.8


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = p2 - p1
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * math.asin(math.sqrt(a))


def _coord(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def candidate_stations(
    stations: list[dict[str, Any]], lat: float, lon: float, radius_miles: float
) -> list[dict[str, Any]]:
    """Open stations within the radius, nearest first, as {id,label,distance_miles}."""
    found = []
    for st in stations:
        if st.get("permanent_closure"):
            continue
        loc = st.get("location") or {}
        slat, slon = _coord(loc.get("latitude")), _coord(loc.get("longitude"))
        if slat is None or slon is None:
            continue
        dist = haversine_miles(lat, lon, slat, slon)
        if dist > radius_miles:
            continue
        brand = (st.get("brand_name") or "").strip()
        name = (st.get("trading_name") or "").strip()
        postcode = (loc.get("postcode") or "").strip()
        head = name if not brand or brand.lower() in name.lower() else f"{brand} - {name}"
        found.append(
            {
                "id": st["node_id"],
                "label": f"{head} ({postcode})" if postcode else head,
                "distance_miles": round(dist, 2),
            }
        )
    found.sort(key=lambda s: s["distance_miles"])
    return found


@dataclass
class Result:
    """Outcome of one comparison."""

    ok: bool
    price: float | None = None
    station: str | None = None
    last_updated: str | None = None
    incomplete: bool = True
    missing: tuple[str, ...] = ()
    reason: str | None = None  # why not ok: "no_e10_price" | "api_unreachable" | ...


def compute_cheapest(
    prices: list[dict[str, Any]], watched_ids: list[str], fuel_type: str = "E10"
) -> Result:
    """Cheapest price among watched stations; missing ones flag incomplete data."""
    by_id = {p.get("node_id"): p for p in prices}
    candidates: list[tuple[float, str, str | None]] = []
    missing: list[str] = []
    for sid in watched_ids:
        entry = by_id.get(sid)
        price = None
        updated = None
        if entry:
            for fp in entry.get("fuel_prices") or []:
                if fp.get("fuel_type") == fuel_type and isinstance(
                    fp.get("price"), (int, float)
                ) and fp["price"] > 0:
                    price, updated = float(fp["price"]), fp.get("price_last_updated")
                    break
        if price is None:
            missing.append((entry or {}).get("trading_name") or sid)
        else:
            candidates.append((price, entry.get("trading_name") or sid, updated))
    if not candidates:
        return Result(ok=False, incomplete=True, missing=tuple(missing), reason="no_e10_price")
    price, name, updated = min(candidates, key=lambda c: c[0])
    return Result(
        ok=True,
        price=price,
        station=name,
        last_updated=updated,
        incomplete=bool(missing),
        missing=tuple(missing),
    )
