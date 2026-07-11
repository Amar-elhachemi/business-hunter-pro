"""
services/overture_service.py
-------------------------------
Overture Maps Foundation publishes a genuinely free, open places dataset
(backed by contributions from Meta, Microsoft, Amazon, TomTom, and
others) as public GeoParquet files on S3/Azure - no API key, no
per-request billing, no rate-limited free tier that runs out. This
module queries it directly via DuckDB's spatial + httpfs extensions,
which can pull just the rows in a bounding box without downloading the
full (75M+ row) global dataset.

This is used as an optional SECOND source alongside OSM/Overpass: after
an OSM search, businesses found here that AREN'T already in the OSM
results get merged in, catching real coverage gaps rather than just
duplicating what OSM already found.

Requires the `duckdb` package (`pip install duckdb`). This is kept as
an optional dependency - if it isn't installed, this whole feature
degrades to "not available" rather than crashing the app.

Docs: https://docs.overturemaps.org/guides/places/

IMPORTANT SCHEMA NOTE: Overture's original `categories` (primary/
alternate) property is deprecated and scheduled for removal in the
September 2026 release, replaced by `basic_category` and the richer
`taxonomy` property (introduced Oct-Dec 2025). This module deliberately
queries the NEW properties only, so it keeps working after that
removal instead of breaking the month categories disappears.
"""

from __future__ import annotations

import math
import threading
from dataclasses import dataclass
from typing import List, Optional

import requests

from models.business import Business

STAC_CATALOG_URL = "https://stac.overturemaps.org/catalog.json"
S3_BASE = "s3://overturemaps-us-west-2"

# Fallback used only if the STAC catalog lookup fails (offline, DNS
# blocked, endpoint down). Kept here so the feature still works, just
# potentially against a slightly stale release, rather than failing
# outright. Update periodically - Overture ships monthly releases.
FALLBACK_RELEASE = "2026-06-17.0"

MIN_CONFIDENCE = 0.6  # Overture's own guide recommends filtering low-confidence rows
MAX_ROWS = 300
REQUEST_TIMEOUT = 10

# Broad keyword sets matched against each place's basic_category +
# taxonomy.primary + taxonomy.hierarchy (all lowercased and joined into
# one searchable blob per row). Substring/ILIKE matching against the
# hierarchy path is deliberately more forgiving than an exact enum
# match, since Overture's taxonomy has ~2,100 granular leaf categories
# that would be impractical to enumerate exhaustively here.
CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "Restaurant": ["restaurant"],
    "Cafe": ["cafe", "coffee"],
    "Hotel": ["hotel", "lodging", "accommodation"],
    "Bakery": ["bakery"],
    "Gym": ["gym", "fitness"],
    "Lawyer": ["lawyer", "legal", "attorney"],
    "Doctor": ["doctor", "physician", "medical_clinic", "health_and_medical"],
    "Dentist": ["dentist", "dental"],
    "School": ["school", "education"],
    "Pharmacy": ["pharmacy", "drugstore"],
    "Supermarket": ["supermarket", "grocery"],
    "Beauty Salon": ["beauty_salon", "beauty_and_spa", "hair_salon", "spa"],
    "Barber": ["barber"],
    "Car Dealer": ["car_dealer", "auto_dealer", "automotive"],
    "Mechanic": ["auto_repair", "car_repair", "mechanic"],
}


class OvertureUnavailableError(Exception):
    """Raised when duckdb isn't installed, or the query genuinely can't run."""


@dataclass
class _Point:
    lat: float
    lon: float


_connection_lock = threading.Lock()
_connection = None
_extensions_ready = False
_release_cache: Optional[str] = None


def is_available() -> bool:
    """Cheap check the UI can use to decide whether to even show the option."""
    try:
        import duckdb  # noqa: F401
        return True
    except ImportError:
        return False


def _get_connection():
    """Lazily creates and caches a single DuckDB connection with spatial/httpfs loaded."""
    global _connection, _extensions_ready
    import duckdb

    with _connection_lock:
        if _connection is None:
            _connection = duckdb.connect()
        if not _extensions_ready:
            try:
                _connection.execute("INSTALL spatial; LOAD spatial;")
                _connection.execute("INSTALL httpfs; LOAD httpfs;")
                _connection.execute("SET s3_region='us-west-2';")
                _extensions_ready = True
            except Exception as exc:  # noqa: BLE001 - duckdb.Error and friends
                raise OvertureUnavailableError(
                    f"Could not load DuckDB's spatial/httpfs extensions "
                    f"(requires internet access on first use): {exc}"
                ) from exc
    return _connection


def _resolve_latest_release() -> str:
    """
    Looks up the current release version from Overture's STAC catalog so
    queries don't silently point at a stale hardcoded path forever. Falls
    back to a known-good constant if the lookup fails for any reason.
    """
    global _release_cache
    if _release_cache:
        return _release_cache
    try:
        resp = requests.get(STAC_CATALOG_URL, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        data = resp.json()
        latest = data.get("latest")
        if latest:
            _release_cache = str(latest)
            return _release_cache
    except Exception:  # noqa: BLE001 - network issues, bad JSON, anything
        pass
    _release_cache = FALLBACK_RELEASE
    return _release_cache


def _bbox_from_radius(lat: float, lon: float, radius_m: int) -> tuple[float, float, float, float]:
    """Returns (min_lon, max_lon, min_lat, max_lat) approximating a circle as a box."""
    dlat = radius_m / 111_320.0
    dlon = radius_m / (111_320.0 * max(math.cos(math.radians(lat)), 0.01))
    return (lon - dlon, lon + dlon, lat - dlat, lat + dlat)


def _category_where_clause(category: str) -> str:
    keywords = CATEGORY_KEYWORDS.get(category)
    if not keywords or category == "Any":
        return "TRUE"
    conditions = " OR ".join(f"category_blob ILIKE '%{kw}%'" for kw in keywords)
    return f"({conditions})"


def _first_of(value) -> str:
    """Overture stores contact fields (websites/socials/emails/phones) as lists."""
    if isinstance(value, (list, tuple)) and value:
        return str(value[0])
    if isinstance(value, str):
        return value
    return ""


def _build_address(addresses) -> str:
    if not addresses:
        return ""
    try:
        first = addresses[0]
        # DuckDB returns struct rows as dict-likes when selected as JSON/STRUCT
        if isinstance(first, dict):
            return str(first.get("freeform") or "").strip()
    except Exception:  # noqa: BLE001
        pass
    return ""


def search_overture_places(
    lat: float, lon: float, radius_m: int, category: str = "Any",
) -> tuple[List[Business], Optional[str]]:
    """
    Queries Overture's Places dataset for a bounding box around (lat, lon).
    Returns (businesses, error_message). On any failure, businesses is []
    and error_message explains what went wrong - callers should treat
    this as "source unavailable this time", not a fatal error.
    """
    if not is_available():
        return [], (
            "Overture Maps support requires the 'duckdb' package. "
            "Install it with: pip install duckdb"
        )

    try:
        con = _get_connection()
        release = _resolve_latest_release()
        min_lon, max_lon, min_lat, max_lat = _bbox_from_radius(lat, lon, radius_m)
        category_where = _category_where_clause(category)

        path = f"{S3_BASE}/release/{release}/theme=places/type=place/*"
        sql = f"""
            WITH src AS (
                SELECT
                    id,
                    names.primary AS name,
                    confidence,
                    basic_category,
                    taxonomy.primary AS taxonomy_primary,
                    taxonomy.hierarchy AS taxonomy_hierarchy,
                    websites, socials, emails, phones, addresses,
                    ST_X(geometry) AS lon,
                    ST_Y(geometry) AS lat,
                    lower(
                        coalesce(basic_category, '') || ' ' ||
                        coalesce(taxonomy.primary, '') || ' ' ||
                        coalesce(array_to_string(taxonomy.hierarchy, ' '), '')
                    ) AS category_blob
                FROM read_parquet('{path}', filename=true, hive_partitioning=1)
                WHERE bbox.xmin BETWEEN ? AND ?
                  AND bbox.ymin BETWEEN ? AND ?
                  AND names.primary IS NOT NULL
                  AND confidence >= ?
            )
            SELECT * FROM src WHERE {category_where}
            LIMIT {MAX_ROWS}
        """
        rows = con.execute(sql, [min_lon, max_lon, min_lat, max_lat, MIN_CONFIDENCE]).fetchall()
        columns = [d[0] for d in con.description]
    except Exception as exc:  # noqa: BLE001 - duckdb.Error, network errors, etc.
        return [], f"Overture Maps query failed: {exc}"

    businesses: List[Business] = []
    for row in rows:
        record = dict(zip(columns, row))
        name = record.get("name")
        if not name:
            continue

        category_label = (
            record.get("basic_category") or record.get("taxonomy_primary") or category
        )

        business = Business(
            osm_type="overture",
            name=name,
            category=str(category_label).replace("_", " ").title(),
            address=_build_address(record.get("addresses")),
            latitude=float(record.get("lat") or 0.0),
            longitude=float(record.get("lon") or 0.0),
            phone=_first_of(record.get("phones")),
            website=_first_of(record.get("websites")),
            email=_first_of(record.get("emails")),
            facebook=_first_of([s for s in (record.get("socials") or []) if "facebook" in s.lower()]),
            instagram=_first_of([s for s in (record.get("socials") or []) if "instagram" in s.lower()]),
        )
        business.compute_lead_score()
        businesses.append(business)

    return businesses, None


def merge_new_businesses(
    existing: List[Business], candidates: List[Business], min_distance_m: float = 60.0,
) -> List[Business]:
    """
    Adds only the `candidates` that don't already appear in `existing`,
    matched on name similarity + close proximity. This is what makes
    Overture a genuine coverage supplement rather than a duplicate flood
    on top of OSM results.
    """
    def _normalized(name: str) -> str:
        return "".join(ch for ch in name.lower() if ch.isalnum())

    existing_keys = set()
    for b in existing:
        existing_keys.add((_normalized(b.name), round(b.latitude, 3), round(b.longitude, 3)))

    added: List[Business] = []
    for candidate in candidates:
        is_duplicate = False
        norm_name = _normalized(candidate.name)
        for b in existing:
            if _normalized(b.name) != norm_name:
                continue
            dist_deg = math.hypot(b.latitude - candidate.latitude, b.longitude - candidate.longitude)
            # Rough degree->meter conversion is fine here; this is a coarse
            # "is this obviously the same place" check, not survey-grade.
            if dist_deg * 111_320 < min_distance_m:
                is_duplicate = True
                break
        if not is_duplicate:
            added.append(candidate)

    return existing + added
