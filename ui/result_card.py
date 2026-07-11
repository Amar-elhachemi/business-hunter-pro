"""
ui/result_card.py
-------------------
A single "business card" - the core visual unit of Business Hunter Pro's
results list. Shows all enrichment fields plus action buttons (Maps,
Website, Facebook, Copy Phone, Save, Export).
"""

from __future__ import annotations

from typing import Callable, Optional

import customtkinter as ctk

from models.business import Business
from utils.browser import open_url, open_maps, copy_to_clipboard
from ui import theme

CARD_BG = theme.CARD_BG
CARD_BG_HOVER = theme.CARD_BG_HOVER
CARD_BORDER = theme.CARD_BORDER
TEXT_MUTED = theme.TEXT_MUTED
ACCENT = theme.ACCENT

LEAD_COLORS = theme.LEAD_COLORS


class ResultCard(ctk.CTkFrame):
    def __init__(
        self,
        master,
        business: Business,
        app_root,
        on_save_toggle: Optional[Callable[[Business], None]] = None,
        on_export: Optional[Callable[[Business], None]] = None,
        **kwargs,
    ):
        super().__init__(master, fg_color=CARD_BG, corner_radius=16,
                          border_width=1, border_color=CARD_BORDER, **kwargs)
        self.business = business
        self.app_root = app_root
        self.on_save_toggle = on_save_toggle
        self.on_export = on_export

        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)

        self.grid_columnconfigure(0, weight=1)
        self._build_header()
        self._build_details()
        self._build_buttons()

    # ------------------------------------------------------------------
    def _on_enter(self, _event=None) -> None:
        self.configure(fg_color=CARD_BG_HOVER)

    def _on_leave(self, _event=None) -> None:
        self.configure(fg_color=CARD_BG)

    # ------------------------------------------------------------------
    def _build_header(self) -> None:
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 0))
        header.grid_columnconfigure(0, weight=1)

        name_lbl = ctk.CTkLabel(header, text=self.business.name,
                                 font=ctk.CTkFont(size=17, weight="bold"), anchor="w")
        name_lbl.grid(row=0, column=0, sticky="w")

        badge_color = LEAD_COLORS.get(self.business.lead_label, theme.LEAD_LOW)
        badge = ctk.CTkLabel(
            header,
            text=f"{self.business.lead_emoji} {self.business.lead_label}  ({self.business.lead_score})",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=badge_color,
        )
        badge.grid(row=0, column=1, sticky="e")

        cat_lbl = ctk.CTkLabel(header, text=self.business.category or "Business",
                                font=ctk.CTkFont(size=12), text_color=TEXT_MUTED, anchor="w")
        cat_lbl.grid(row=1, column=0, sticky="w", pady=(2, 0))

    # ------------------------------------------------------------------
    def _build_details(self) -> None:
        details = ctk.CTkFrame(self, fg_color="transparent")
        details.grid(row=1, column=0, sticky="ew", padx=16, pady=(8, 4))
        details.grid_columnconfigure((0, 1), weight=1)

        b = self.business
        rows = [
            ("📍", b.address or "No address"),
            ("🧭", f"{b.latitude:.5f}, {b.longitude:.5f}  •  {b.distance_km} km away"),
            ("📞", b.phone or "No phone listed"),
            ("🌐", b.website or "No website"),
            ("✉️", b.email or "No email"),
            ("🕒", b.opening_hours or "Hours unknown"),
        ]
        if b.rating:
            source_tag = " (Google)" if b.rating_source == "google" else " (OSM)" if b.rating_source else ""
            count_txt = f" · {b.rating_count} reviews" if b.rating_count else ""
            rows.append(("⭐", f"{b.rating} / 5{count_txt}{source_tag}"))

        social_bits = []
        if b.facebook:
            social_bits.append("Facebook ✔")
        if b.instagram:
            social_bits.append("Instagram ✔")
        if b.tiktok:
            social_bits.append("TikTok ✔")
        if social_bits:
            rows.append(("📱", "  ".join(social_bits)))

        for i, (icon, text) in enumerate(rows):
            row_frame = ctk.CTkFrame(details, fg_color="transparent")
            row_frame.grid(row=i // 2, column=i % 2, sticky="w", padx=(0, 12), pady=3)
            ctk.CTkLabel(row_frame, text=icon, font=ctk.CTkFont(size=13)).pack(side="left")
            ctk.CTkLabel(row_frame, text=text, font=ctk.CTkFont(size=12),
                         text_color=TEXT_MUTED, anchor="w").pack(side="left", padx=(6, 0))

    # ------------------------------------------------------------------
    def _build_buttons(self) -> None:
        btn_row = ctk.CTkFrame(self, fg_color="transparent")
        btn_row.grid(row=2, column=0, sticky="ew", padx=16, pady=(6, 14))

        def make_btn(text, command, width=120, fg_color=None):
            return ctk.CTkButton(
                btn_row, text=text, command=command, width=width, height=30,
                corner_radius=8, font=ctk.CTkFont(size=12),
                fg_color=fg_color or theme.BTN_BG, hover_color=ACCENT,
            )

        make_btn("🗺 Maps", lambda: open_url(self.business.google_maps_uri) if self.business.google_maps_uri
                 else open_maps(self.business.latitude, self.business.longitude)).pack(side="left", padx=(0, 6))
        make_btn("🌐 Website", lambda: open_url(self.business.website) if self.business.website else None).pack(side="left", padx=6)
        make_btn("📘 Facebook", lambda: open_url(self.business.facebook) if self.business.facebook else None).pack(side="left", padx=6)
        make_btn("📋 Copy Phone", self._copy_phone, width=110).pack(side="left", padx=6)

        self.save_btn = make_btn(
            "★ Saved" if self.business.saved else "☆ Save",
            self._toggle_save, width=100,
            fg_color=theme.LEAD_HIGH if self.business.saved else None,
        )
        self.save_btn.pack(side="left", padx=6)

        make_btn("⬇ Export", self._export_single, width=100).pack(side="left", padx=6)

    # ------------------------------------------------------------------
    def _copy_phone(self) -> None:
        copy_to_clipboard(self.app_root, self.business.phone)

    def _toggle_save(self) -> None:
        self.business.saved = not self.business.saved
        self.save_btn.configure(
            text="★ Saved" if self.business.saved else "☆ Save",
            fg_color=theme.LEAD_HIGH if self.business.saved else theme.BTN_BG,
        )
        if self.on_save_toggle:
            self.on_save_toggle(self.business)

    def _export_single(self) -> None:
        if self.on_export:
            self.on_export(self.business)
