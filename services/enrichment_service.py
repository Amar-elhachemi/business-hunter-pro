"""
services/enrichment_service.py
---------------------------------
OpenStreetMap tagging is inconsistent - most businesses that DO have a
website are missing an email or social-media tag, even though that info
is sitting right there on their homepage. This module does a best-effort,
read-only fetch of each business's own homepage and scans the raw HTML
for an email address, a Facebook/Instagram/TikTok link, so the lead data
actually reflects reality rather than OSM's sparse tagging.

Design constraints (this must never slow the app to a crawl or hang):
  * Runs many sites concurrently via a small thread pool.
  * Hard per-request timeout + byte cap, so one slow/huge site can't
    stall the batch.
  * Only touches businesses that already have a `website` AND are
    missing at least one of email/facebook/instagram/tiktok.
  * Capped to the top N candidates (by lead score) so a 300-result
    search doesn't try to fetch 300 external websites.
  * Every failure is swallowed silently - enrichment is a bonus, never
    a requirement for the search to succeed.
"""

from __future__ import annotations

import re
import concurrent.futures
from typing import Callable, List, Optional

import requests

from models.business import Business

EMAIL_RE = re.compile(r"[a-zA-Z0-9_.+\-]+@[a-zA-Z0-9\-]+\.[a-zA-Z0-9\-.]{2,}")
FACEBOOK_RE = re.compile(r"https?://(?:www\.)?facebook\.com/[A-Za-z0-9_.\-/]+", re.IGNORECASE)
INSTAGRAM_RE = re.compile(r"https?://(?:www\.)?instagram\.com/[A-Za-z0-9_.\-/]+", re.IGNORECASE)
TIKTOK_RE = re.compile(r"https?://(?:www\.)?tiktok\.com/@?[A-Za-z0-9_.\-/]+", re.IGNORECASE)

REQUEST_TIMEOUT = 5          # seconds - keep short, this runs per-site in bulk
MAX_BYTES = 250_000          # don't download an entire heavy site, homepage head is enough
USER_AGENT = "BusinessHunterPro/1.0 (+lead-generation desktop app; contact-info scan)"

# Emails that show up in HTML but are noise, not a real business contact
EMAIL_DOMAIN_BLOCKLIST = {
    "example.com", "sentry.io", "wixpress.com", "godaddy.com", "schema.org",
    "w3.org", "gstatic.com", "googleapis.com", "cloudflare.com",
}
IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp")


def _needs_enrichment(business: Business) -> bool:
    return bool(business.website) and not all(
        [business.email, business.facebook, business.instagram, business.tiktok]
    )


def _fetch_homepage_html(url: str) -> Optional[str]:
    if not url:
        return None
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    try:
        with requests.get(
            url, timeout=REQUEST_TIMEOUT, headers={"User-Agent": USER_AGENT}, stream=True
        ) as resp:
            if resp.status_code >= 400:
                return None
            content = bytearray()
            for chunk in resp.iter_content(8192):
                content.extend(chunk)
                if len(content) >= MAX_BYTES:
                    break
            encoding = resp.encoding or "utf-8"
            return bytes(content).decode(encoding, errors="ignore")
    except requests.RequestException:
        return None
    except Exception:  # noqa: BLE001 - enrichment must never raise
        return None


def _pick_clean_email(html: str) -> str:
    for match in EMAIL_RE.findall(html):
        domain = match.split("@")[-1].lower()
        if domain in EMAIL_DOMAIN_BLOCKLIST:
            continue
        if match.lower().endswith(IMAGE_EXTENSIONS):
            continue
        return match
    return ""


def enrich_business(business: Business) -> Business:
    """Best-effort single-business enrichment. Never raises."""
    if not _needs_enrichment(business):
        return business

    html = _fetch_homepage_html(business.website)
    if not html:
        return business

    if not business.email:
        business.email = _pick_clean_email(html)
    if not business.facebook:
        m = FACEBOOK_RE.search(html)
        if m:
            business.facebook = m.group(0)
    if not business.instagram:
        m = INSTAGRAM_RE.search(html)
        if m:
            business.instagram = m.group(0)
    if not business.tiktok:
        m = TIKTOK_RE.search(html)
        if m:
            business.tiktok = m.group(0)

    return business


def enrich_businesses(
    businesses: List[Business],
    limit: int = 40,
    max_workers: int = 8,
    on_progress: Optional[Callable[[int, int], None]] = None,
) -> List[Business]:
    """
    Enriches up to `limit` of the highest-priority candidates concurrently.
    Mutates and returns the same `businesses` list; lead scores are
    recomputed afterward since new social data can change them.
    """
    candidates = [b for b in businesses if _needs_enrichment(b)]
    # Enrich the most promising leads first - they're the ones a user will
    # actually act on, so it's worth spending the network budget there.
    candidates.sort(key=lambda b: -b.lead_score)
    candidates = candidates[:limit]

    if not candidates:
        return businesses

    completed = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = [executor.submit(enrich_business, b) for b in candidates]
        for future in concurrent.futures.as_completed(futures):
            try:
                future.result()
            except Exception:  # noqa: BLE001
                pass
            completed += 1
            if on_progress:
                on_progress(completed, len(candidates))

    for b in businesses:
        b.compute_lead_score()

    return businesses
