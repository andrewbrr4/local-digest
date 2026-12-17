"""Address → place, via the US Census geocoder (free, no key). US-only for now."""

import asyncio
from dataclasses import dataclass

import httpx

CENSUS_URL = "https://geocoding.geo.census.gov/geocoder/geographies/onelineaddress"


@dataclass
class Place:
    matched_address: str
    lat: float
    lng: float
    city: str | None
    county: str | None
    state: str | None
    zip: str | None


class GeocodeError(Exception):
    pass


def _strip_suffix(name: str, suffixes: tuple[str, ...]) -> str:
    for s in suffixes:
        if name.endswith(s):
            return name[: -len(s)].strip()
    return name


async def geocode(address: str) -> Place:
    params = {
        "address": address,
        "benchmark": "Public_AR_Current",
        "vintage": "ACS2025_Current",
        "format": "json",
    }
    # The Census geocoder is free but flaky under load: retry transient failures.
    async with httpx.AsyncClient(timeout=15) as client:
        for attempt in range(4):
            try:
                resp = await client.get(CENSUS_URL, params=params)
                resp.raise_for_status()
                data = resp.json()
                break
            except (httpx.TransportError, httpx.HTTPStatusError, ValueError) as e:
                status = getattr(getattr(e, "response", None), "status_code", 500)
                if attempt == 3 or status < 500:
                    raise GeocodeError("The address lookup service is unavailable.") from e
                await asyncio.sleep(0.5 * 2**attempt)
    matches = data.get("result", {}).get("addressMatches", [])
    if not matches:
        raise GeocodeError("We couldn't find that address. Try including city and state.")
    m = matches[0]
    geos = m.get("geographies", {})
    comps = m.get("addressComponents", {})

    place = (geos.get("Incorporated Places") or geos.get("Census Designated Places") or [{}])[0]
    county = (geos.get("Counties") or [{}])[0]
    city = place.get("NAME")
    if city:
        city = _strip_suffix(city, (" city", " town", " village", " borough", " CDP"))
    return Place(
        matched_address=m.get("matchedAddress", address),
        lat=float(m["coordinates"]["y"]),
        lng=float(m["coordinates"]["x"]),
        city=city or comps.get("city", "").title() or None,
        county=county.get("NAME"),
        state=comps.get("state"),
        zip=comps.get("zip"),
    )
