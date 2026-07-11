"""
services/google_places_service.py
------------------------------------
OPTIONAL enrichment source. Unlike OSM/Overpass, this uses Google's
official Places API (New) - never scraping - and requires the user's
own API key, entered in Settings. This costs real money per request
(billed to the user's own Google Cloud project), so it is:

  * Off by default.
  * Only ever invoked when the user explicitly checks "Enrich with
    Google Ratings" AND has saved a key in Settings.
  * Capped to a small, user-configurable number of top leads per
    search, so a single click can't generate a surprise bill.
  * Requesting the minimal field mask needed (rating data unavoidably
    triggers the "Enterprise" SKU tier, so we bundle a few useful
    Contact-tier fields into the same call rather than paying twice).

Docs: https://developers.google.com/maps/documentation/places/web-service/text-search
"""

from __future__ import annotations

import concurrent.futures
import time
from typing import Callable, List, Optional

import requests

from models.business import Business

TEXT_SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"
REQUEST_TIMEOUT = 8

# Requesting `rating`/`userRatingCount` triggers Google's Enterprise SKU
# regardless of what else is in the mask, so we bundle a handful of
# additional Contact-tier fields into the same call - it doesn't cost
# extra since billing is by the single highest tier in the request, and
# it means one paid call gives us everything useful instead of two.
FIELD_MASK = ",".join([
    "places.id",
    "places.rating",
    "places.userRatingCount",
    "places.googleMapsUri",
    "places.internationalPhoneNumber",
    "places.websiteUri",
    "places.currentOpeningHours.weekdayDescriptions",
])


class GooglePlacesError(Exception):
    """Raised for auth failures or quota errors - distinct from a simple 'no match'."""


def _build_text_query(business: Business) -> str:
    # Searching by name + address (or name + city from what we have) gives
    # far better match accuracy than name alone, which matters since we
    # only take the top result.
    location_hint = business.address if business.address and "not available" not in business.address.lower() else ""
    return f"{business.name} {location_hint}".strip()


def fetch_place_data(api_key: str, business: Business) -> Optional[dict]:
    """
    Looks up a single business via Text Search (New), biased toward its
    known coordinates. Returns a dict of matched fields, or None if no
    confident match was found. Raises GooglePlacesError for auth/quota
    problems so the caller can stop the whole batch instead of silently
    treating every subsequent lookup as "no match".
    """
    payload = {
        "textQuery": _build_text_query(business),
        "locationBias": {
            "circle": {
                "center": {"latitude": business.latitude, "longitude": business.longitude},
                "radius": 500.0,
            }
        },
        "maxResultCount": 1,
    }
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": FIELD_MASK,
    }

    try:
        resp = requests.post(TEXT_SEARCH_URL, json=payload, headers=headers, timeout=REQUEST_TIMEOUT)
    except requests.RequestException as exc:
        raise GooglePlacesError(f"Could not reach Google Places API: {exc}") from exc

    if resp.status_code in (401, 403):
        raise GooglePlacesError(
            "Google rejected the API key (401/403). Check that Places API (New) is "
            "enabled and billing is active on your Google Cloud project."
        )
    if resp.status_code == 429:
        raise GooglePlacesError("Google Places API quota/rate limit exceeded for your key.")
    if resp.status_code != 200:
        raise GooglePlacesError(f"Google Places API returned status {resp.status_code}: {resp.text[:200]}")

    try:
        data = resp.json()
    except ValueError as exc:
        raise GooglePlacesError("Google Places API returned an invalid response.") from exc

    places = data.get("places", [])
    if not places:
        return None
    return places[0]


def enrich_business_with_google(api_key: str, business: Business) -> bool:
    """Applies Google Places data to `business` in place. Returns True if enriched."""
    place = fetch_place_data(api_key, business)
    if not place:
        return False

    if place.get("rating") is not None:
        business.rating = float(place["rating"])
        business.rating_count = int(place.get("userRatingCount", 0))
        business.rating_source = "google"
    if place.get("googleMapsUri"):
        business.google_maps_uri = place["googleMapsUri"]
    if not business.phone and place.get("internationalPhoneNumber"):
        business.phone = place["internationalPhoneNumber"]
    if not business.website and place.get("websiteUri"):
        business.website = place["websiteUri"]
    if not business.opening_hours:
        hours = place.get("currentOpeningHours", {}).get("weekdayDescriptions")
        if hours:
            business.opening_hours = "; ".join(hours)

    return True


def enrich_businesses_with_google(
    api_key: str,
    businesses: List[Business],
    limit: int = 20,
    max_workers: int = 4,
    on_progress: Optional[Callable[[int, int], None]] = None,
) -> tuple[int, Optional[str]]:
    """
    Enriches up to `limit` of the highest-priority leads with real Google
    ratings/contact data. Returns (enriched_count, fatal_error_message).

    A modest thread pool (default 4 workers) is used since these are
    billed, real API calls - we don't want to burst far past whatever
    per-second quota the user's project has configured.
    """
    if not api_key or not api_key.strip():
        return 0, "No Google API key configured in Settings."

    candidates = sorted(businesses, key=lambda b: -b.lead_score)[:limit]
    if not candidates:
        return 0, None

    enriched_count = 0
    fatal_error: Optional[str] = None
    completed = 0
    lock_error_seen = False

    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_business = {
            executor.submit(enrich_business_with_google, api_key, b): b for b in candidates
        }
        for future in concurrent.futures.as_completed(future_to_business):
            completed += 1
            try:
                if future.result():
                    enriched_count += 1
            except GooglePlacesError as exc:
                # An auth/quota error applies to every subsequent call too -
                # no point burning more paid requests once we've seen one.
                if not lock_error_seen:
                    fatal_error = str(exc)
                    lock_error_seen = True
            except Exception:  # noqa: BLE001 - never let one bad lookup kill the batch
                pass
            if on_progress:
                on_progress(completed, len(candidates))
            if lock_error_seen:
                break

    return enriched_count, fatal_error
