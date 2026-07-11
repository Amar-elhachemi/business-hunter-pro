"""
ui/about_view.py
-------------------
Static "About" screen with app info, data sources, and a short usage
tip. Keeps the app feeling like a polished, complete commercial product.
"""

from __future__ import annotations

import customtkinter as ctk
from ui import theme


ABOUT_TEXT = (
    "Business Hunter Pro helps web developers, digital agencies, freelancers, "
    "and sales teams discover local businesses that are strong candidates for "
    "a new website or digital marketing services.\n\n"
    "Search results are sourced entirely from OpenStreetMap community data via "
    "the Nominatim geocoder and the Overpass API, with automatic failover "
    "across multiple public Overpass mirrors for reliability.\n\n"
    "Every lead is automatically scored based on its existing digital footprint "
    "(website, phone, social profiles) so you can focus your outreach on the "
    "businesses most likely to need your services."
)


class AboutView(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)

        card = ctk.CTkFrame(self, fg_color=theme.CARD_BG, corner_radius=16,
                             border_width=1, border_color=theme.CARD_BORDER)
        card.pack(fill="both", expand=True, padx=4, pady=4)

        ctk.CTkLabel(card, text="🏹 Business Hunter Pro",
                     font=ctk.CTkFont(size=24, weight="bold")).pack(anchor="w", padx=24, pady=(24, 4))
        ctk.CTkLabel(card, text="Version 1.0.0", font=ctk.CTkFont(size=13),
                     text_color=theme.TEXT_MUTED).pack(anchor="w", padx=24, pady=(0, 20))

        body = ctk.CTkLabel(card, text=ABOUT_TEXT, font=ctk.CTkFont(size=13),
                             text_color=theme.TEXT_BODY, justify="left", wraplength=640, anchor="w")
        body.pack(anchor="w", padx=24, pady=(0, 20), fill="x")

        ctk.CTkLabel(card, text="Data sources: OpenStreetMap • Nominatim • Overpass API",
                     font=ctk.CTkFont(size=11), text_color=theme.TEXT_FAINT).pack(anchor="w", padx=24, pady=(0, 24))
