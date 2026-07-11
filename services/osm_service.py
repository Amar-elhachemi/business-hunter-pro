"""
services/osm_service.py
------------------------
All networking logic for Business Hunter Pro:

  * Geocoding a free-text location via Nominatim (rate-limit compliant).
  * Searching nearby businesses via the Overpass API, automatically
    failing over between multiple public Overpass mirrors, with
    per-request retries and exponential backoff.
  * Parsing raw Overpass JSON into clean `Business` model instances.
  * De-duplication, distance/lead-score enrichment, result capping, and
    a short-lived in-memory cache so repeat searches don't hammer public
    infrastructure.

This module performs NO GUI work and raises typed exceptions
(`GeocodeError`, `OverpassError`) so the UI layer can present clean,
user-friendly error messages. Every network call goes through a shared
`requests.Session` with low-level retries (via urllib3) as a first line
of defense, with our own higher-level failover logic on top of that.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Callable, List, Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from models.business import Business
from services import enrichment_service

# ---------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"

# Public Overpass mirrors, tried in order. More mirrors = fewer total
# search failures, since any single one of these can be slow, rate
# limiting us, or temporarily down at any given moment.
OVERPASS_SERVERS = [
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass-api.de/api/interpreter",
    "https://overpass.osm.ch/api/interpreter",
    "https://overpass.nchc.org.tw/api/interpreter",
]

USER_AGENT = "BusinessHunterPro/1.0 (+lead-generation desktop app)"

REQUEST_TIMEOUT = 25  # seconds, per attempt
MAX_ATTEMPTS_PER_SERVER = 2
BACKOFF_BASE_SECONDS = 0.6

# Nominatim's usage policy caps free public requests to ~1/sec. We track
# the last call time here so repeated searches never exceed that, even
# if the user searches back-to-back.
_NOMINATIM_MIN_INTERVAL = 1.05
_nominatim_lock = threading.Lock()
_last_nominatim_call = 0.0

# Cap how many results we render/enrich per search - keeps the UI snappy
# and bounds how many external sites we hit during enrichment. Results
# are capped AFTER sorting by lead score, so the most useful leads are
# always kept.
MAX_RESULTS = 200

# Short-lived cache: repeating the exact same search within this window
# reuses the prior (already enriched) result set instead of re-querying
# Overpass and re-scanning websites.
_CACHE_TTL_SECONDS = 600
_cache_lock = threading.Lock()
_cache: dict[tuple, tuple[float, list, "GeoPoint", int]] = {}

# Maps the friendly category names shown in the UI dropdown to the
# underlying OSM tag(s) used to build the Overpass query. A category can
# map to multiple key=value pairs (searched with OR semantics).
CATEGORY_TAG_MAP: dict[str, list[tuple[str, str]]] = {
    "Restaurant": [("amenity", "restaurant")],
    "Cafe": [("amenity", "cafe")],
    "Hotel": [("tourism", "hotel")],
    "Bakery": [("shop", "bakery")],
    "Gym": [("leisure", "fitness_centre")],
    "Lawyer": [("office", "lawyer")],
    "Doctor": [("amenity", "doctors")],
    "Dentist": [("amenity", "dentist")],
    "School": [("amenity", "school")],
    "Pharmacy": [("amenity", "pharmacy")],
    "Supermarket": [("shop", "supermarket")],
    "Beauty Salon": [("shop", "beauty")],
    "Barber": [("shop", "hairdresser")],
    "Car Dealer": [("shop", "car")],
    "Mechanic": [("shop", "car_repair")],
}


# When searching "Any", raw amenity/shop tags include a lot of street
# furniture and public infrastructure that isn't a business lead at all
# (benches, waste bins, parking, ATMs...). These are excluded via
# Overpass's own negative-match syntax so they never come back in the
# first place, rather than being filtered client-side after the fact.
_ANY_CATEGORY_EXCLUDED_VALUES = [
    "bench", "waste_basket", "waste_disposal", "recycling", "parking",
    "parking_space", "parking_entrance", "bicycle_parking", "atm",
    "toilets", "drinking_water", "fountain", "post_box", "telephone",
    "vending_machine", "clock", "bbq", "shelter", "grave_yard",
    "bicycle_repair_station", "charging_station", "fire_hydrant",
    "street_lamp", "waste_water_plant", "loading_dock",
]


class GeocodeError(Exception):
    """Raised when a location string cannot be resolved to coordinates."""


class OverpassError(Exception):
    """Raised when every Overpass mirror fails to answer a query."""


@dataclass
class GeoPoint:
    lat: float
    lon: float
    display_name: str


# ---------------------------------------------------------------------
# Shared HTTP session with low-level retry/backoff baked in
# ---------------------------------------------------------------------

def _build_session() -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=2,
        backoff_factor=0.5,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET", "POST"],
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers.update({"User-Agent": USER_AGENT})
    return session


_session = _build_session()


# ---------------------------------------------------------------------
# Geocoding
# ---------------------------------------------------------------------

def _respect_nominatim_rate_limit() -> None:
    """Blocks briefly if needed so we never exceed ~1 request/second."""
    global _last_nominatim_call
    with _nominatim_lock:
        elapsed = time.monotonic() - _last_nominatim_call
        if elapsed < _NOMINATIM_MIN_INTERVAL:
            time.sleep(_NOMINATIM_MIN_INTERVAL - elapsed)
        _last_nominatim_call = time.monotonic()


def geocode_location(query: str) -> GeoPoint:
    """Resolve a free-text location (city, address, etc.) to lat/lon."""
    if not query or not query.strip():
        raise GeocodeError("Please enter a location to search.")

    params = {"q": query, "format": "json", "limit": 1, "addressdetails": 1}

    _respect_nominatim_rate_limit()
    try:
        resp = _session.get(NOMINATIM_URL, params=params, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        data = resp.json()
    except requests.Timeout as exc:
        raise GeocodeError("The geocoding service timed out. Please try again.") from exc
    except requests.RequestException as exc:
        raise GeocodeError(f"Could not reach the geocoding service: {exc}") from exc
    except ValueError as exc:
        raise GeocodeError("The geocoding service returned an invalid response.") from exc

    if not data:
        raise GeocodeError(f"No location found for '{query}'. Try a more specific search.")

    top = data[0]
    try:
        return GeoPoint(lat=float(top["lat"]), lon=float(top["lon"]), display_name=top.get("display_name", query))
    except (KeyError, ValueError) as exc:
        raise GeocodeError("The geocoding service returned an unexpected result format.") from exc


# ---------------------------------------------------------------------
# Overpass query building
# ---------------------------------------------------------------------

def _build_query(lat: float, lon: float, radius_m: int, category: str) -> str:
    """Builds an Overpass QL query for the given category within a radius."""
    tag_pairs = CATEGORY_TAG_MAP.get(category)

    if category == "Any" or not tag_pairs:
        # "Any OSM amenity" - broad search across common business-bearing
        # tags, with non-commercial infrastructure explicitly excluded so
        # results stay focused on actual leads.
        exclusion = "".join(f'["amenity"!="{v}"]' for v in _ANY_CATEGORY_EXCLUDED_VALUES)
        filters = [
            f'node["amenity"]{exclusion}(around:{radius_m},{lat},{lon});',
            f'way["amenity"]{exclusion}(around:{radius_m},{lat},{lon});',
            f'node["shop"](around:{radius_m},{lat},{lon});',
            f'way["shop"](around:{radius_m},{lat},{lon});',
            f'node["office"](around:{radius_m},{lat},{lon});',
        ]
    else:
        filters = []
        for key, value in tag_pairs:
            filters.append(f'node["{key}"="{value}"](around:{radius_m},{lat},{lon});')
            filters.append(f'way["{key}"="{value}"](around:{radius_m},{lat},{lon});')

    body = "\n  ".join(filters)
    query = f"""
[out:json][timeout:{REQUEST_TIMEOUT}];
(
  {body}
);
out center tags;
"""
    return query


# ---------------------------------------------------------------------
# Overpass execution with automatic multi-server failover
# ---------------------------------------------------------------------

def _looks_like_overpass_error(raw: dict) -> Optional[str]:
    """
    Overpass sometimes returns HTTP 200 with an error embedded in the
    JSON body (e.g. a 'remark' about a timed-out or rejected query), or
    a payload with no 'elements' key at all. Treat both as failures so
    we fail over to the next mirror instead of silently returning zero
    results.
    """
    if "elements" not in raw:
        return "Response did not contain any results."
    remark = raw.get("remark")
    if remark and "error" in str(remark).lower():
        return str(remark)
    return None


def run_overpass_query(query: str, on_status: Optional[Callable[[str], None]] = None) -> dict:
    """
    Executes an Overpass QL query, automatically trying each mirror in
    `OVERPASS_SERVERS` in order (with a couple of attempts each) until
    one succeeds.

    `on_status` is an optional callback(str) used to report progress
    back to the UI (e.g. "Trying server 2/5...").
    """
    last_error: Optional[Exception] = None

    for index, server in enumerate(OVERPASS_SERVERS, start=1):
        for attempt in range(1, MAX_ATTEMPTS_PER_SERVER + 1):
            if on_status:
                suffix = f" (attempt {attempt})" if attempt > 1 else ""
                on_status(f"Searching via server {index}/{len(OVERPASS_SERVERS)}{suffix}...")
            try:
                resp = _session.post(
                    server, data={"data": query}, timeout=REQUEST_TIMEOUT,
                )
                if resp.status_code == 429:
                    last_error = OverpassError("Server is rate-limiting requests.")
                    break  # don't hammer a rate-limited mirror; move to the next one
                if resp.status_code != 200:
                    last_error = OverpassError(f"Server responded with status {resp.status_code}")
                    time.sleep(BACKOFF_BASE_SECONDS * attempt)
                    continue

                data = resp.json()
                error_reason = _looks_like_overpass_error(data)
                if error_reason:
                    last_error = OverpassError(error_reason)
                    time.sleep(BACKOFF_BASE_SECONDS * attempt)
                    continue

                return data
            except requests.Timeout as exc:
                last_error = OverpassError("Request timed out.")
                time.sleep(BACKOFF_BASE_SECONDS * attempt)
            except requests.RequestException as exc:
                last_error = exc
                time.sleep(BACKOFF_BASE_SECONDS * attempt)
            except ValueError as exc:
                last_error = OverpassError(f"Invalid JSON from server: {exc}")
                time.sleep(BACKOFF_BASE_SECONDS * attempt)

    raise OverpassError(
        f"All {len(OVERPASS_SERVERS)} Overpass servers failed to respond. Last error: {last_error}"
    )


# ---------------------------------------------------------------------
# Parsing raw elements -> Business objects
# ---------------------------------------------------------------------

def _first(tags: dict, *keys: str) -> str:
    for k in keys:
        if tags.get(k):
            return str(tags[k])
    return ""


def _extract_social(tags: dict, network: str) -> str:
    """Looks across a handful of common tagging conventions for a social link."""
    candidates = [f"contact:{network}", network, f"social:{network}"]
    for c in candidates:
        if tags.get(c):
            return str(tags[c])
    return ""


def _clean_phone(raw_phone: str) -> str:
    """Takes the first number if multiple are semicolon/comma separated, trims whitespace."""
    if not raw_phone:
        return ""
    first = raw_phone.split(";")[0].split(",")[0].strip()
    return " ".join(first.split())  # collapse internal whitespace


def _build_address(tags: dict) -> str:
    parts = [
        tags.get("addr:housenumber", ""),
        tags.get("addr:street", ""),
        tags.get("addr:city") or tags.get("addr:place", ""),
        tags.get("addr:postcode", ""),
    ]
    address = " ".join(p for p in parts if p).strip()
    if address:
        return address
    if tags.get("addr:full"):
        return str(tags["addr:full"])
    return "Address not available on OSM"


def parse_elements(raw: dict, category_label: str) -> List[Business]:
    """Converts raw Overpass JSON elements into a de-duplicated Business list."""
    elements = raw.get("elements", [])
    results: List[Business] = []
    seen_keys: set[str] = set()

    for el in elements:
        tags = el.get("tags", {}) or {}
        name = tags.get("name")
        if not name:
            continue  # skip unnamed nodes - not useful leads

        if el["type"] == "node":
            lat, lon = el.get("lat"), el.get("lon")
        else:
            center = el.get("center", {})
            lat, lon = center.get("lat"), center.get("lon")

        if lat is None or lon is None:
            continue

        phone = _clean_phone(_first(tags, "contact:phone", "phone", "contact:mobile"))

        # De-dupe on name+coords (catches the same POI mapped as both a
        # node and a way) AND on name+phone (catches chain locations
        # entered twice at slightly different coordinates).
        coord_key = f"{name.strip().lower()}|{round(lat, 4)}|{round(lon, 4)}"
        phone_key = f"{name.strip().lower()}|{phone}" if phone else None
        if coord_key in seen_keys or (phone_key and phone_key in seen_keys):
            continue
        seen_keys.add(coord_key)
        if phone_key:
            seen_keys.add(phone_key)

        rating = None
        rating_source = ""
        if tags.get("stars"):
            try:
                rating = float(tags["stars"])
                rating_source = "osm"
            except ValueError:
                rating = None

        business = Business(
            osm_type=el["type"],
            osm_id=el.get("id", 0),
            name=name,
            category=category_label,
            address=_build_address(tags),
            latitude=float(lat),
            longitude=float(lon),
            phone=phone,
            website=_first(tags, "contact:website", "website", "url"),
            email=_first(tags, "contact:email", "email"),
            facebook=_extract_social(tags, "facebook"),
            instagram=_extract_social(tags, "instagram"),
            tiktok=_extract_social(tags, "tiktok"),
            opening_hours=tags.get("opening_hours", ""),
            rating=rating,
            rating_source=rating_source,
        )
        business.compute_lead_score()
        results.append(business)

    return results


# ---------------------------------------------------------------------
# Public high-level search function
# ---------------------------------------------------------------------

def _cache_key(location: str, category: str, radius_m: int) -> tuple:
    return (location.strip().lower(), category, radius_m)


def search_businesses(
    location: str,
    category: str,
    radius_m: int,
    on_status: Optional[Callable[[str], None]] = None,
    use_cache: bool = True,
    enrich: bool = True,
) -> tuple[List[Business], GeoPoint, int]:
    """
    High-level orchestration: geocode -> build query -> run with
    failover -> parse -> de-dupe -> distance/score -> cap -> enrich.

    Returns (businesses, origin, total_found_before_cap). The third
    value lets the UI honestly say "showing top 200 of 743 results"
    instead of silently truncating.
    """
    key = _cache_key(location, category, radius_m)
    if use_cache:
        with _cache_lock:
            cached = _cache.get(key)
        if cached and (time.monotonic() - cached[0]) < _CACHE_TTL_SECONDS:
            if on_status:
                on_status("Loaded from recent search cache.")
            _, businesses, origin, total = cached
            return businesses, origin, total

    if on_status:
        on_status("Resolving location...")
    origin = geocode_location(location)

    query = _build_query(origin.lat, origin.lon, radius_m, category)
    raw = run_overpass_query(query, on_status=on_status)

    if on_status:
        on_status("Processing results...")
    businesses = parse_elements(raw, category)

    for b in businesses:
        b.compute_distance_from(origin.lat, origin.lon)

    businesses.sort(key=lambda b: (-b.lead_score, b.distance_km))

    total_found = len(businesses)
    if total_found > MAX_RESULTS:
        businesses = businesses[:MAX_RESULTS]

    if enrich and businesses:
        if on_status:
            on_status(f"Enriching top leads with contact details (0/{min(len(businesses), 40)})...")

        def _progress(done: int, total: int) -> None:
            if on_status:
                on_status(f"Enriching top leads with contact details ({done}/{total})...")

        enrichment_service.enrich_businesses(businesses, on_progress=_progress)
        businesses.sort(key=lambda b: (-b.lead_score, b.distance_km))

    if use_cache:
        with _cache_lock:
            _cache[key] = (time.monotonic(), businesses, origin, total_found)

    return businesses, origin, total_found


def clear_cache() -> None:
    with _cache_lock:
        _cache.clear()
