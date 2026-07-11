"""
ui/export_view.py
-------------------
Lets the user export their saved leads (or the most recent search
results) to CSV, Excel, JSON, or PDF.
"""

from __future__ import annotations

from tkinter import messagebox

import customtkinter as ctk

from utils import storage
from utils.exporter import export_leads
from ui import theme

FORMATS = ["CSV", "Excel (.xlsx)", "JSON", "PDF"]
FORMAT_KEYS = {"CSV": "csv", "Excel (.xlsx)": "xlsx", "JSON": "json", "PDF": "pdf"}


class ExportView(ctk.CTkFrame):
    def __init__(self, master, app_root, get_dashboard_results, **kwargs):
        """
        `get_dashboard_results` is a zero-arg callable returning the
        current in-memory search results list, so the Export tab can
        offer "export current search results" without tight coupling.
        """
        super().__init__(master, fg_color="transparent", **kwargs)
        self.app_root = app_root
        self.get_dashboard_results = get_dashboard_results

        header = ctk.CTkLabel(self, text="⬇️ Export Leads", font=ctk.CTkFont(size=20, weight="bold"))
        header.pack(anchor="w", padx=4, pady=(0, 16))

        card = ctk.CTkFrame(self, fg_color=theme.CARD_BG, corner_radius=16,
                             border_width=1, border_color=theme.CARD_BORDER)
        card.pack(fill="x", padx=4, pady=4)

        ctk.CTkLabel(card, text="Data source", font=ctk.CTkFont(size=13, weight="bold")).pack(
            anchor="w", padx=18, pady=(18, 4))
        self.source_var = ctk.StringVar(value="saved")
        ctk.CTkRadioButton(card, text="Saved leads", variable=self.source_var, value="saved").pack(
            anchor="w", padx=24, pady=2)
        ctk.CTkRadioButton(card, text="Current search results", variable=self.source_var, value="search").pack(
            anchor="w", padx=24, pady=(2, 14))

        ctk.CTkLabel(card, text="Format", font=ctk.CTkFont(size=13, weight="bold")).pack(
            anchor="w", padx=18, pady=(4, 4))
        self.format_menu = ctk.CTkOptionMenu(card, values=FORMATS, width=200)
        self.format_menu.set("CSV")
        self.format_menu.pack(anchor="w", padx=24, pady=(0, 18))

        self.export_btn = ctk.CTkButton(card, text="Export Now", height=40, corner_radius=10,
                                         fg_color=theme.ACCENT, hover_color=theme.ACCENT_HOVER,
                                         command=self._do_export)
        self.export_btn.pack(anchor="w", padx=18, pady=(0, 18))

        self.info_label = ctk.CTkLabel(self, text="", font=ctk.CTkFont(size=12), text_color=theme.TEXT_MUTED)
        self.info_label.pack(anchor="w", padx=4, pady=(12, 0))

    def _do_export(self) -> None:
        source = self.source_var.get()
        businesses = storage.load_saved_leads() if source == "saved" else self.get_dashboard_results()

        if not businesses:
            messagebox.showwarning("Business Hunter Pro", "There is nothing to export yet.")
            return

        fmt_label = self.format_menu.get()
        fmt = FORMAT_KEYS[fmt_label]
        settings = storage.load_settings()

        try:
            path = export_leads(businesses, settings["export_folder"], "business_hunter_export", fmt)
            self.info_label.configure(text=f"✅ Exported {len(businesses)} leads to: {path}")
            messagebox.showinfo("Business Hunter Pro", f"Exported {len(businesses)} leads to:\n{path}")
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Business Hunter Pro", f"Export failed: {exc}")
