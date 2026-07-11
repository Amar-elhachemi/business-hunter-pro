"""
ui/theme.py
-------------
Centralized color palette. Every color is a (light_mode, dark_mode) tuple,
which is CustomTkinter's native format for colors that should follow the
user's appearance-mode setting automatically - no manual re-theming logic
needed anywhere else in the app.

Previously, every UI file hardcoded its own dark-only hex strings, which
meant the "Light mode" option in Settings only affected a handful of
built-in CTk widgets and left every custom panel/card stuck in dark
colors - broken in practice. Centralizing the palette here fixes that at
the root instead of patching each screen individually.
"""

from __future__ import annotations

# App-level backgrounds
APP_BG = ("#F3F4F9", "#101119")
SIDEBAR_BG = ("#FFFFFF", "#15161F")

# Cards / panels
CARD_BG = ("#FFFFFF", "#1E1F29")
CARD_BG_HOVER = ("#F0F1F8", "#242637")
CARD_BORDER = ("#E1E3EE", "#2A2C3A")

# Text
TEXT_MUTED = ("#5B5D70", "#9A9CB0")
TEXT_FAINT = ("#9799AA", "#565873")
TEXT_BODY = ("#33344A", "#C7C9D9")

# Accent / interactive
ACCENT = ("#4C6FE0", "#6C8CFF")
ACCENT_HOVER = ("#3D5AC2", "#5A78E0")
BTN_BG = ("#EEF0FA", "#2E3148")
ACTIVE_NAV_BG = ("#EAEDFA", "#2E3148")

# Lead-score badges (kept vivid in both modes - these are status colors,
# not neutral UI chrome, so they intentionally shift less than text/bg)
LEAD_HIGH = ("#1E9E56", "#3DDC84")
LEAD_MEDIUM = ("#B8860B", "#F5C542")
LEAD_LOW = ("#D1453A", "#F5544D")

LEAD_COLORS = {"HIGH": LEAD_HIGH, "MEDIUM": LEAD_MEDIUM, "LOW": LEAD_LOW}
