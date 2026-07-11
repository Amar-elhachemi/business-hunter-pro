"""
ui/stats_cards.py
-------------------
Top-of-dashboard statistic cards (Businesses Found, No Website, Has
Website, Phone Available, Saved Leads, Average Rating). Pure
presentation - call `update_stats()` whenever the underlying result set
changes.
"""

from __future__ import annotations

from typing import List

import customtkinter as ctk

from models.business import Business
from ui import theme

CARD_BG = theme.CARD_BG
CARD_BORDER = theme.CARD_BORDER
ACCENT = theme.ACCENT


class StatCard(ctk.CTkFrame):
    def __init__(self, master, title: str, icon: str, **kwargs):
        super().__init__(master, fg_color=CARD_BG, corner_radius=14,
                          border_width=1, border_color=CARD_BORDER, **kwargs)

        self.icon_label = ctk.CTkLabel(self, text=icon, font=ctk.CTkFont(size=20))
        self.icon_label.pack(anchor="w", padx=16, pady=(14, 0))

        self.value_label = ctk.CTkLabel(self, text="0", font=ctk.CTkFont(size=26, weight="bold"))
        self.value_label.pack(anchor="w", padx=16, pady=(2, 0))

        self.title_label = ctk.CTkLabel(self, text=title, font=ctk.CTkFont(size=12),
                                         text_color=theme.TEXT_MUTED)
        self.title_label.pack(anchor="w", padx=16, pady=(0, 14))

    def set_value(self, value: str) -> None:
        self.value_label.configure(text=value)


class StatsCardsRow(ctk.CTkFrame):
    """A responsive row of StatCard widgets summarizing the current result set."""

    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)

        self.cards: dict[str, StatCard] = {}
        specs = [
            ("found", "Businesses Found", "🏢"),
            ("no_website", "No Website", "🚫"),
            ("has_website", "Has Website", "🌐"),
            ("phone", "Phone Available", "📞"),
            ("saved", "Saved Leads", "⭐"),
            ("rating", "Average Rating", "⭐"),
        ]

        for i, (key, title, icon) in enumerate(specs):
            card = StatCard(self, title=title, icon=icon)
            card.grid(row=0, column=i, padx=8, pady=4, sticky="nsew")
            self.grid_columnconfigure(i, weight=1)
            self.cards[key] = card

    def update_stats(self, businesses: List[Business], saved_count: int) -> None:
        total = len(businesses)
        no_website = sum(1 for b in businesses if not b.website)
        has_website = total - no_website
        with_phone = sum(1 for b in businesses if b.phone)
        ratings = [b.rating for b in businesses if b.rating]
        avg_rating = round(sum(ratings) / len(ratings), 1) if ratings else 0.0

        self.cards["found"].set_value(str(total))
        self.cards["no_website"].set_value(str(no_website))
        self.cards["has_website"].set_value(str(has_website))
        self.cards["phone"].set_value(str(with_phone))
        self.cards["saved"].set_value(str(saved_count))
        self.cards["rating"].set_value(str(avg_rating) if avg_rating else "N/A")
