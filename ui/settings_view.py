"""
ui/settings_view.py
---------------------
App preferences: appearance mode, color theme, default search radius,
and export folder location. Persisted via utils/storage.py.
"""

from __future__ import annotations

from tkinter import filedialog, messagebox

import customtkinter as ctk

from utils import storage
from ui import theme

RADIUS_LABELS = {500: "500 m", 1000: "1 km", 2000: "2 km", 3000: "3 km",
                 5000: "5 km", 10000: "10 km", 20000: "20 km", 50000: "50 km"}
RADIUS_VALUES = {v: k for k, v in RADIUS_LABELS.items()}


class SettingsView(ctk.CTkFrame):
    def __init__(self, master, app_root, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.app_root = app_root
        self.settings = storage.load_settings()

        header = ctk.CTkLabel(self, text="⚙️ Settings", font=ctk.CTkFont(size=20, weight="bold"))
        header.pack(anchor="w", padx=4, pady=(0, 16))

        card = ctk.CTkFrame(self, fg_color=theme.CARD_BG, corner_radius=16,
                             border_width=1, border_color=theme.CARD_BORDER)
        card.pack(fill="x", padx=4, pady=4)

        # Appearance mode
        ctk.CTkLabel(card, text="Appearance", font=ctk.CTkFont(size=13, weight="bold")).grid(
            row=0, column=0, sticky="w", padx=18, pady=(18, 4))
        self.appearance_menu = ctk.CTkOptionMenu(card, values=["dark", "light", "system"],
                                                  command=self._on_appearance_change, width=180)
        self.appearance_menu.set(self.settings.get("appearance_mode", "dark"))
        self.appearance_menu.grid(row=0, column=1, sticky="w", padx=18, pady=(18, 4))

        # Color theme
        ctk.CTkLabel(card, text="Theme color", font=ctk.CTkFont(size=13, weight="bold")).grid(
            row=1, column=0, sticky="w", padx=18, pady=4)
        self.theme_menu = ctk.CTkOptionMenu(card, values=["blue", "green", "dark-blue"],
                                             command=self._on_theme_change, width=180)
        self.theme_menu.set(self.settings.get("color_theme", "blue"))
        self.theme_menu.grid(row=1, column=1, sticky="w", padx=18, pady=4)

        # Default radius
        ctk.CTkLabel(card, text="Default search radius", font=ctk.CTkFont(size=13, weight="bold")).grid(
            row=2, column=0, sticky="w", padx=18, pady=4)
        self.radius_menu = ctk.CTkOptionMenu(card, values=list(RADIUS_LABELS.values()),
                                              command=self._on_radius_change, width=180)
        self.radius_menu.set(RADIUS_LABELS.get(self.settings.get("default_radius_m", 3000), "3 km"))
        self.radius_menu.grid(row=2, column=1, sticky="w", padx=18, pady=4)

        # Export folder
        ctk.CTkLabel(card, text="Export folder", font=ctk.CTkFont(size=13, weight="bold")).grid(
            row=3, column=0, sticky="w", padx=18, pady=(4, 18))
        folder_row = ctk.CTkFrame(card, fg_color="transparent")
        folder_row.grid(row=3, column=1, sticky="w", padx=18, pady=(4, 18))
        self.folder_entry = ctk.CTkEntry(folder_row, width=260)
        self.folder_entry.insert(0, self.settings.get("export_folder", ""))
        self.folder_entry.pack(side="left", padx=(0, 8))
        ctk.CTkButton(folder_row, text="Browse", width=90, command=self._browse_folder).pack(side="left")

        ctk.CTkButton(self, text="Save Settings", height=40, corner_radius=10,
                      fg_color=theme.ACCENT, hover_color=theme.ACCENT_HOVER,
                      command=self._save).pack(anchor="w", padx=4, pady=16)

        self._build_google_section()

    def _build_google_section(self) -> None:
        card = ctk.CTkFrame(self, fg_color=theme.CARD_BG, corner_radius=16,
                            border_width=1, border_color=theme.CARD_BORDER)
        card.pack(fill="x", padx=4, pady=(8, 4))

        ctk.CTkLabel(card, text="🌐 Google Places API (optional)",
                     font=ctk.CTkFont(size=15, weight="bold")).pack(anchor="w", padx=18, pady=(18, 4))

        disclaimer = (
            "Real Google ratings and review counts require your own Google Cloud API key.\n"
            "This is billed by Google to YOUR account, not covered by this app. Costs vary by "
            "the fields requested and your monthly volume, but a rating lookup typically falls "
            "in Google's \"Enterprise\" pricing tier - check your Google Cloud console's pricing "
            "page for current per-1,000-request rates before enabling this.\n"
            "This app only calls Google's official Places API (New) - never scrapes Google Maps."
        )
        ctk.CTkLabel(card, text=disclaimer, font=ctk.CTkFont(size=11), text_color=theme.TEXT_MUTED,
                     justify="left", wraplength=620, anchor="w").pack(anchor="w", padx=18, pady=(0, 14), fill="x")

        ctk.CTkLabel(card, text="API Key", font=ctk.CTkFont(size=13, weight="bold")).pack(
            anchor="w", padx=18, pady=(0, 4))
        key_row = ctk.CTkFrame(card, fg_color="transparent")
        key_row.pack(anchor="w", padx=18, pady=(0, 14), fill="x")
        self.google_key_entry = ctk.CTkEntry(key_row, width=380, show="•",
                                              placeholder_text="Paste your Google Places API key")
        self.google_key_entry.insert(0, self.settings.get("google_api_key", ""))
        self.google_key_entry.pack(side="left", padx=(0, 8))
        self.show_key_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(key_row, text="Show", variable=self.show_key_var,
                         command=self._toggle_key_visibility, width=20).pack(side="left")

        ctk.CTkLabel(card, text="Max leads to enrich per search (cost control)",
                     font=ctk.CTkFont(size=13, weight="bold")).pack(anchor="w", padx=18, pady=(0, 4))
        self.google_limit_entry = ctk.CTkEntry(card, width=100)
        self.google_limit_entry.insert(0, str(self.settings.get("google_enrich_limit", 20)))
        self.google_limit_entry.pack(anchor="w", padx=18, pady=(0, 8))

        ctk.CTkLabel(
            card, text="Only the top-scoring leads (by lead score) are enriched, so you never "
                       "pay to look up businesses you weren't going to contact anyway.",
            font=ctk.CTkFont(size=11), text_color=theme.TEXT_FAINT, justify="left", wraplength=620,
        ).pack(anchor="w", padx=18, pady=(0, 8))

        ctk.CTkButton(card, text="Get a Google Places API key ↗", height=32, width=220,
                      fg_color="transparent", border_width=1, border_color=theme.CARD_BORDER,
                      hover_color=theme.BTN_BG,
                      command=lambda: __import__("webbrowser").open(
                          "https://developers.google.com/maps/documentation/places/web-service/get-api-key"
                      )).pack(anchor="w", padx=18, pady=(0, 18))

    def _toggle_key_visibility(self) -> None:
        self.google_key_entry.configure(show="" if self.show_key_var.get() else "•")

    def _on_appearance_change(self, value: str) -> None:
        ctk.set_appearance_mode(value)

    def _on_theme_change(self, _value: str) -> None:
        messagebox.showinfo(
            "Business Hunter Pro",
            "Theme color will apply after restarting the application.",
        )

    def _on_radius_change(self, _value: str) -> None:
        pass  # captured on save

    def _browse_folder(self) -> None:
        folder = filedialog.askdirectory(initialdir=self.folder_entry.get() or ".")
        if folder:
            self.folder_entry.delete(0, "end")
            self.folder_entry.insert(0, folder)

    def _save(self) -> None:
        self.settings["appearance_mode"] = self.appearance_menu.get()
        self.settings["color_theme"] = self.theme_menu.get()
        self.settings["default_radius_m"] = RADIUS_VALUES.get(self.radius_menu.get(), 3000)
        self.settings["export_folder"] = self.folder_entry.get().strip() or self.settings["export_folder"]
        self.settings["google_api_key"] = self.google_key_entry.get().strip()
        try:
            limit = int(self.google_limit_entry.get().strip())
            self.settings["google_enrich_limit"] = max(1, min(limit, 100))
        except ValueError:
            self.settings["google_enrich_limit"] = 20
        storage.save_settings(self.settings)
        messagebox.showinfo("Business Hunter Pro", "Settings saved successfully.")
