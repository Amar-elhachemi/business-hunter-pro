"""
utils/storage.py
------------------
Lightweight local persistence layer. No database required - saved leads
and user settings are stored as plain JSON files next to the app, which
keeps the project easy to inspect, back up, or version control.
"""

from __future__ import annotations

import json
import os
from typing import Any, List

from models.business import Business

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAVED_LEADS_PATH = os.path.join(BASE_DIR, "saved_leads", "saved_leads.json")
SETTINGS_PATH = os.path.join(BASE_DIR, "saved_leads", "settings.json")

DEFAULT_SETTINGS = {
    "appearance_mode": "dark",       # dark | light
    "color_theme": "blue",           # blue | green | dark-blue
    "default_radius_m": 3000,
    "export_folder": os.path.join(BASE_DIR, "exports"),
    "google_api_key": "",            # optional, user-supplied, never shipped/hardcoded
    "google_enrich_limit": 20,       # max leads enriched per search (cost control)
}


def _ensure_parent(path: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)


# ---------------------------------------------------------------------
# Saved leads
# ---------------------------------------------------------------------

def load_saved_leads() -> List[Business]:
    if not os.path.exists(SAVED_LEADS_PATH):
        return []
    try:
        with open(SAVED_LEADS_PATH, "r", encoding="utf-8") as f:
            raw = json.load(f)
        return [Business.from_dict(item) for item in raw]
    except (json.JSONDecodeError, OSError):
        return []


def save_leads_list(leads: List[Business]) -> None:
    _ensure_parent(SAVED_LEADS_PATH)
    with open(SAVED_LEADS_PATH, "w", encoding="utf-8") as f:
        json.dump([b.to_dict() for b in leads], f, indent=2, ensure_ascii=False)


def add_saved_lead(business: Business) -> List[Business]:
    leads = load_saved_leads()
    if not any(b.id == business.id for b in leads):
        business.saved = True
        leads.append(business)
        save_leads_list(leads)
    return leads


def remove_saved_lead(business_id: str) -> List[Business]:
    leads = load_saved_leads()
    leads = [b for b in leads if b.id != business_id]
    save_leads_list(leads)
    return leads


def is_lead_saved(business_id: str) -> bool:
    return any(b.id == business_id for b in load_saved_leads())


# ---------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------

def load_settings() -> dict[str, Any]:
    if not os.path.exists(SETTINGS_PATH):
        return dict(DEFAULT_SETTINGS)
    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        merged = dict(DEFAULT_SETTINGS)
        merged.update(data)
        return merged
    except (json.JSONDecodeError, OSError):
        return dict(DEFAULT_SETTINGS)


def save_settings(settings: dict[str, Any]) -> None:
    _ensure_parent(SETTINGS_PATH)
    with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
        json.dump(settings, f, indent=2, ensure_ascii=False)
