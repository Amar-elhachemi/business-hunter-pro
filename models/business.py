"""
models/business.py
-------------------
Core data model representing a single business/lead discovered via the
OpenStreetMap / Overpass search pipeline.

The Business dataclass is intentionally "flat" (mostly primitive fields)
so that it can be trivially serialized to JSON, CSV, Excel or PDF by the
exporter utilities without any custom encoders.
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass, field, asdict
from typing import Optional


@dataclass
class Business:
    """Represents a single business/lead with all enrichment data."""

    # --- identity -----------------------------------------------------
    id: str = ""                      # stable hash id (derived if empty)
    osm_type: str = ""                # "node" | "way" | "relation"
    osm_id: int = 0

    # --- core info ------------------------------------------------------
    name: str = "Unnamed Business"
    category: str = ""
    address: str = ""
    latitude: float = 0.0
    longitude: float = 0.0

    # --- contact / digital footprint ------------------------------------
    phone: str = ""
    website: str = ""
    email: str = ""
    facebook: str = ""
    instagram: str = ""
    tiktok: str = ""
    opening_hours: str = ""

    # --- ratings / scoring ------------------------------------------------
    rating: Optional[float] = None
    rating_count: int = 0              # number of reviews backing `rating`
    rating_source: str = ""           # "osm" | "google" | "" (unknown)
    google_maps_uri: str = ""          # direct Google Maps link, if fetched via Places API
    distance_km: float = 0.0
    lead_score: int = 0
    lead_label: str = "LOW"           # HIGH | MEDIUM | LOW

    # --- app state ------------------------------------------------------
    saved: bool = False

    def __post_init__(self) -> None:
        if not self.id:
            basis = f"{self.osm_type}:{self.osm_id}:{self.name}:{self.latitude}:{self.longitude}"
            self.id = hashlib.md5(basis.encode("utf-8")).hexdigest()[:16]

    # ------------------------------------------------------------------
    # Lead scoring
    # ------------------------------------------------------------------
    def compute_lead_score(self) -> None:
        """
        Calculates a lead score based on the presence/absence of a
        digital footprint. Higher score == better sales lead (i.e. the
        business likely NEEDS a website / digital services).

        Scoring rules (as specified by product requirements):
            No website        -> +40
            Phone exists       -> +20
            Facebook exists    -> +10
            Instagram exists   -> +10
            Website exists     -> -40
        """
        score = 0

        if not self.website:
            score += 40
        else:
            score -= 40

        if self.phone:
            score += 20
        if self.facebook:
            score += 10
        if self.instagram:
            score += 10

        # Clamp into a sane 0-100 range for a cleaner UI progress bar.
        score = max(0, min(100, score + 40))  # +40 baseline shifts range to 0-100
        self.lead_score = score

        # Thresholds are deliberately set so that any business which
        # already has a website (max possible shifted score: 40, when
        # phone + facebook + instagram are all also present) can never
        # be classified above LOW - having a site already means this
        # isn't a strong lead for "you need a website" outreach.
        if score >= 70:
            self.lead_label = "HIGH"
        elif score >= 45:
            self.lead_label = "MEDIUM"
        else:
            self.lead_label = "LOW"

    @property
    def lead_emoji(self) -> str:
        return {"HIGH": "🟢", "MEDIUM": "🟡", "LOW": "🔴"}.get(self.lead_label, "🔴")

    # ------------------------------------------------------------------
    # Geo helpers
    # ------------------------------------------------------------------
    def compute_distance_from(self, origin_lat: float, origin_lon: float) -> None:
        """Haversine distance in kilometers from a given origin point."""
        self.distance_km = round(
            _haversine(origin_lat, origin_lon, self.latitude, self.longitude), 2
        )

    @property
    def maps_url(self) -> str:
        return f"https://www.google.com/maps?q={self.latitude},{self.longitude}"

    # ------------------------------------------------------------------
    # Serialization
    # ------------------------------------------------------------------
    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Business":
        known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**known)


def _haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance between two points on Earth, in kilometers."""
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))
