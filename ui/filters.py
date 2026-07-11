"""
ui/filters.py
--------------
Filter controls applied to the current in-memory result set (client-side
filtering - no re-fetching from the network required). Any change fires
`on_change` so the parent view can re-render the filtered list.
"""

from __future__ import annotations

from typing import Callable, List

import customtkinter as ctk

from models.business import Business
from ui import theme


class FiltersPanel(ctk.CTkFrame):
    def __init__(self, master, on_change: Callable[[], None], **kwargs):
        super().__init__(master, fg_color=theme.CARD_BG, corner_radius=14,
                          border_width=1, border_color=theme.CARD_BORDER, **kwargs)
        self.on_change = on_change

        self.no_website_var = ctk.BooleanVar(value=False)
        self.has_phone_var = ctk.BooleanVar(value=False)
        self.has_email_var = ctk.BooleanVar(value=False)
        self.min_score_var = ctk.IntVar(value=0)
        self.max_distance_var = ctk.DoubleVar(value=50.0)

        title = ctk.CTkLabel(self, text="Filters", font=ctk.CTkFont(size=14, weight="bold"))
        title.grid(row=0, column=0, columnspan=4, sticky="w", padx=14, pady=(12, 6))

        ctk.CTkCheckBox(self, text="No website only", variable=self.no_website_var,
                         command=self._changed).grid(row=1, column=0, padx=14, pady=6, sticky="w")
        ctk.CTkCheckBox(self, text="Has phone", variable=self.has_phone_var,
                         command=self._changed).grid(row=1, column=1, padx=14, pady=6, sticky="w")
        ctk.CTkCheckBox(self, text="Has email", variable=self.has_email_var,
                         command=self._changed).grid(row=1, column=2, padx=14, pady=6, sticky="w")

        score_label = ctk.CTkLabel(self, text="Min lead score: 0", font=ctk.CTkFont(size=12))
        score_label.grid(row=2, column=0, padx=14, pady=(6, 2), sticky="w")
        self._score_label = score_label
        score_slider = ctk.CTkSlider(self, from_=0, to=100, number_of_steps=20,
                                      variable=self.min_score_var, command=self._score_changed)
        score_slider.grid(row=3, column=0, columnspan=2, padx=14, pady=(0, 10), sticky="ew")

        dist_label = ctk.CTkLabel(self, text="Max distance: 50 km", font=ctk.CTkFont(size=12))
        dist_label.grid(row=2, column=2, padx=14, pady=(6, 2), sticky="w")
        self._dist_label = dist_label
        dist_slider = ctk.CTkSlider(self, from_=1, to=50, number_of_steps=49,
                                     variable=self.max_distance_var, command=self._dist_changed)
        dist_slider.grid(row=3, column=2, columnspan=2, padx=14, pady=(0, 10), sticky="ew")

        self.grid_columnconfigure((0, 1, 2, 3), weight=1)

    def _score_changed(self, value) -> None:
        self._score_label.configure(text=f"Min lead score: {int(float(value))}")
        self._changed()

    def _dist_changed(self, value) -> None:
        self._dist_label.configure(text=f"Max distance: {float(value):.0f} km")
        self._changed()

    def _changed(self) -> None:
        self.on_change()

    def apply(self, businesses: List[Business]) -> List[Business]:
        """Returns the filtered subset of `businesses` based on current controls."""
        result = businesses
        if self.no_website_var.get():
            result = [b for b in result if not b.website]
        if self.has_phone_var.get():
            result = [b for b in result if b.phone]
        if self.has_email_var.get():
            result = [b for b in result if b.email]
        min_score = self.min_score_var.get()
        if min_score > 0:
            result = [b for b in result if b.lead_score >= min_score]
        max_distance = self.max_distance_var.get()
        result = [b for b in result if b.distance_km <= max_distance]
        return result
