"""
ui/sidebar.py
--------------
Left-hand navigation sidebar, styled like Notion/Discord/Linear: dark
background, icon + label nav items, active-state highlighting.
"""

from __future__ import annotations

from typing import Callable

import customtkinter as ctk

from ui import theme

SIDEBAR_BG = theme.SIDEBAR_BG
ACTIVE_BG = theme.ACTIVE_NAV_BG
ACCENT = theme.ACCENT
TEXT_MUTED = theme.TEXT_MUTED

NAV_ITEMS = [
    ("dashboard", "🏠", "Dashboard"),
    ("search", "🔍", "Search"),
    ("saved", "⭐", "Saved Leads"),
    ("export", "⬇️", "Export"),
    ("settings", "⚙️", "Settings"),
    ("about", "ℹ️", "About"),
]


class Sidebar(ctk.CTkFrame):
    def __init__(self, master, on_navigate: Callable[[str], None], **kwargs):
        super().__init__(master, fg_color=SIDEBAR_BG, corner_radius=0, width=220, **kwargs)
        self.grid_propagate(False)
        self.on_navigate = on_navigate
        self.buttons: dict[str, ctk.CTkButton] = {}
        self.active_key = "dashboard"

        logo = ctk.CTkLabel(self, text="🏹 Business Hunter", font=ctk.CTkFont(size=18, weight="bold"))
        logo.pack(anchor="w", padx=20, pady=(24, 4))
        sub = ctk.CTkLabel(self, text="PRO", font=ctk.CTkFont(size=11, weight="bold"), text_color=ACCENT)
        sub.pack(anchor="w", padx=20, pady=(0, 24))

        for key, icon, label in NAV_ITEMS:
            btn = ctk.CTkButton(
                self, text=f"  {icon}   {label}", anchor="w",
                fg_color="transparent", hover_color=ACTIVE_BG,
                text_color=TEXT_MUTED, font=ctk.CTkFont(size=13),
                height=42, corner_radius=10,
                command=lambda k=key: self._select(k),
            )
            btn.pack(fill="x", padx=12, pady=3)
            self.buttons[key] = btn

        self._select("dashboard", fire_callback=False)

        version_lbl = ctk.CTkLabel(self, text="v1.0.0 — Commercial Build",
                                    font=ctk.CTkFont(size=10), text_color=theme.TEXT_FAINT)
        version_lbl.pack(side="bottom", pady=16)

    def _select(self, key: str, fire_callback: bool = True) -> None:
        self.active_key = key
        for k, btn in self.buttons.items():
            if k == key:
                btn.configure(fg_color=ACTIVE_BG, text_color="white")
            else:
                btn.configure(fg_color="transparent", text_color=TEXT_MUTED)
        if fire_callback:
            self.on_navigate(key)
