<div align="center">

# 🏹 Business Hunter Pro

**A desktop lead-generation tool for web developers, agencies, and freelancers —
find local businesses that actually need a website or digital marketing help.**

Built by [**eLhashMIX**](https://elhash.dev) · Source-available (use only, no modification) · Python + CustomTkinter

![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-blue)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License](https://img.shields.io/badge/license-custom%20(use--only)-orange)

</div>

---

## What it does

Point it at a location, pick a category, and Business Hunter Pro finds local
businesses in that area — then automatically scores each one as a lead based
on how thin its digital footprint is. No website + no socials = a business
that probably needs your services. Already got a slick site, Facebook page,
and Instagram? Deprioritized automatically.

Everything runs locally on your machine. No account, no server, no
subscription required for the core features — it's built on free, open
map data by default, with optional paid enrichment sources you can turn on
if you want richer data and are willing to pay for it.

## Features

- 🖥️ **Modern dark/light desktop UI** — real theme switching, not just a
  cosmetic toggle (every panel, card, and button follows your appearance mode)
- 🔍 **Search by location + category + radius**, 15 built-in categories or "Any"
- 🟢🟡🔴 **Automatic lead scoring** — HIGH / MEDIUM / LOW based on digital
  footprint (no website, has phone, has socials, etc.)
- 🧵 **Fully threaded, non-blocking search** — the UI never freezes, even on
  a slow connection or a large result set
- 🔁 **Automatic failover across 5 Overpass mirrors** — one mirror down or
  rate-limiting you doesn't kill your search
- 🧠 **Website enrichment** — for leads that do have a website, the app scans
  the homepage for a real email address and social links OSM never tagged
- 🗺️ **Optional Overture Maps supplement** — free, open, no API key, catches
  businesses OSM's community tagging missed (see below)
- ⭐ **Optional Google Places enrichment** — bring your own API key for real
  ratings and review counts on your top leads (paid by Google, off by default)
- 📌 **Save leads locally**, filter by website/phone/email/score/distance
- 📤 **Export to CSV, Excel, JSON, or PDF**
- ⚙️ Configurable theme, default radius, export folder, and enrichment limits
- 🛡️ **Never crashes** — every network call is wrapped, every failure shows a
  clear message instead of a stack trace

## Screenshots

## Screenshots

<p align="center">
  <img src="assets/screenshots/dashboard.png" alt="Dashboard" width="32%">
  <img src="assets/screenshots/result-card.png" alt="Result Card" width="32%">
  <img src="assets/screenshots/settings.png" alt="Settings" width="32%">
</p>

## Installation

Requires **Python 3.10+**.

```bash
git clone https://github.com/Amar-elhachemi/business-hunter-pro.git
cd business-hunter-pro
pip install -r requirements.txt
python app.py
```

That's it — no API keys or accounts needed to start finding leads.

## How search works

1. **Nominatim** turns your location text into coordinates (rate-limit
   compliant — never fires more than ~1 request/second).
2. **Overpass API** searches OpenStreetMap for businesses in that radius,
   automatically trying 5 public mirrors in order if one is down or
   rate-limiting you.
3. Results are de-duplicated, distance- and lead-scored, and capped at 200
   (sorted by lead score first, so you never lose your best leads to the cap).
4. The top-scoring leads get a background **website scan** for missing
   email/social links — never slows down the initial results, runs
   concurrently with a hard timeout per site.
5. *(optional)* **Overture Maps** and/or **Google Places** enrichment layers
   on top — see below.

## Optional: Overture Maps (free, no API key)

[Overture Maps Foundation](https://overturemaps.org) — backed by Meta,
Microsoft, Amazon, and TomTom — publishes a genuinely open, free places
dataset. Check **"Also check Overture Maps"** on the Search tab and the app
will query it directly (via DuckDB, reading public GeoParquet files on S3 —
no key, no billing, no rate-limited free tier that runs out) and merge in
any businesses OSM's community tagging missed. Requires the `duckdb` package,
already included in `requirements.txt`.

> Note: Overture's data schema changes over time — this app queries their
> current `basic_category`/`taxonomy` properties rather than the older
> `categories` property, which Overture has scheduled for removal.

## Optional: Google Places API (paid, real ratings)

OSM has almost no reliable rating data. If you want real Google ratings and
review counts:

1. Create a Google Cloud project, enable **Places API (New)**, generate an API key.
2. **Settings → Google Places API (optional)** → paste the key, set a
   per-search enrichment cap (default 20 — only your top-scoring leads get
   looked up, so you're not paying to check out businesses you weren't going
   to contact anyway).
3. Check **"Enrich top leads with real Google ratings"** before searching.

**This is billed by Google to your own account.** Rating lookups fall into
Google's "Enterprise" pricing tier — check the
[Places API pricing page](https://developers.google.com/maps/documentation/places/web-service/usage-and-billing)
for current rates before enabling it.

This app **only calls Google's official Places API**. It does not, and will
not, scrape Google Maps — that violates Google's Terms of Service and isn't
something this project does.

## Project structure

```
app.py                       Entry point
models/
    business.py               Business dataclass, lead scoring, distance math
services/
    osm_service.py             Nominatim + Overpass search, failover, caching
    enrichment_service.py      Website scan for missing email/social links
    overture_service.py        Optional free Overture Maps supplement
    google_places_service.py   Optional paid Google ratings enrichment
ui/
    theme.py                   Centralized light/dark color palette
    main_window.py              Top-level window, sidebar/view wiring
    sidebar.py                  Left navigation
    dashboard.py                Search panel + paginated results grid
    result_card.py               Single business result card
    stats_cards.py               Summary statistic cards
    filters.py                   Client-side result filters
    saved_leads_view.py, export_view.py, settings_view.py, about_view.py
utils/
    browser.py, exporter.py, storage.py
```

## Data sources & honesty notes

- **[OpenStreetMap](https://www.openstreetmap.org)** — community-mapped, so
  coverage and contact-detail completeness vary a lot by region.
- **[Nominatim](https://nominatim.org)** — geocoding.
- **[Overpass API](https://overpass-api.de)** — POI queries, 5-mirror failover.
- **[Overture Maps](https://overturemaps.org)** *(optional)* — free, open,
  no key required.
- **[Google Places API](https://developers.google.com/maps/documentation/places/web-service)**
  *(optional)* — real ratings, requires your own paid API key.

Businesses without a `name` tag are skipped since they're not useful leads.
Contact fields are only as complete as the underlying data source tagged
them — this app enriches what it can (website scans, optional paid/free
supplements) but doesn't invent data that isn't there.

## Contributing

Issues and PRs welcome. If you're adding a new data source, please follow
the existing pattern in `services/` — return `(results, error_message)`
tuples, never raise for "source unavailable," and keep any paid API behind
an explicit opt-in with a clear cost disclaimer.

## License

This is **not** MIT or another open-source license. It's a custom
**source-available, use-only license**: anyone can download and run
Business Hunter Pro, free, for personal or commercial use — but modifying,
redistributing, or publishing derivative copies isn't permitted without
written permission from the author.

Full terms: [LICENSE](LICENSE) · Copyright © 2026 [eLhashMIX](https://elhash.dev)

> **Heads up on GitHub's fork button:** GitHub's public-repo "Fork" feature
> isn't controlled by license text — anyone can still click it and copy the
> repo. The license doesn't stop that technically, but it does make
> distributing or building on that fork a license violation. If you want to
> reduce forking itself (not just the legal right to redistribute), that
> requires an organization account with GitHub's "disable forking" setting —
> a plain personal public repo can't fully prevent forking, only make it
> against the terms.
