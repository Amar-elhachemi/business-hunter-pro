"""
ui/saved_leads_view.py
------------------------
Displays all locally bookmarked leads (persisted via utils/storage.py)
as a scrollable card list, with the ability to un-save or export any of
them.
"""

from __future__ import annotations

from tkinter import messagebox

import customtkinter as ctk

from ui.result_card import ResultCard
from utils import storage
from utils.exporter import export_leads
from ui import theme


class SavedLeadsView(ctk.CTkFrame):
    def __init__(self, master, app_root, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.app_root = app_root

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        header = ctk.CTkLabel(self, text="⭐ Saved Leads", font=ctk.CTkFont(size=20, weight="bold"))
        header.grid(row=0, column=0, sticky="w", padx=4, pady=(0, 4))

        self.count_label = ctk.CTkLabel(self, text="", font=ctk.CTkFont(size=12), text_color=theme.TEXT_MUTED)
        self.count_label.grid(row=1, column=0, sticky="w", padx=4, pady=(0, 12))

        self.scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.scroll.grid(row=2, column=0, sticky="nsew", padx=4)
        self.scroll.grid_columnconfigure(0, weight=1)

        self.refresh()

    def refresh(self) -> None:
        for widget in self.scroll.winfo_children():
            widget.destroy()

        leads = storage.load_saved_leads()
        self.count_label.configure(text=f"{len(leads)} lead(s) saved locally")

        if not leads:
            empty = ctk.CTkLabel(self.scroll, text="No saved leads yet. Save leads from the Search tab.",
                                  font=ctk.CTkFont(size=13), text_color=theme.TEXT_FAINT)
            empty.grid(row=0, column=0, pady=40)
            return

        for i, business in enumerate(leads):
            card = ResultCard(
                self.scroll, business, self.app_root,
                on_save_toggle=self._on_save_toggle,
                on_export=self._on_export_single,
            )
            card.grid(row=i, column=0, sticky="ew", padx=4, pady=6)

    def _on_save_toggle(self, business) -> None:
        if not business.saved:
            storage.remove_saved_lead(business.id)
        else:
            storage.add_saved_lead(business)
        self.refresh()

    def _on_export_single(self, business) -> None:
        settings = storage.load_settings()
        try:
            path = export_leads([business], settings["export_folder"],
                                 filename_base=f"lead_{business.id}", fmt="csv")
            messagebox.showinfo("Business Hunter Pro", f"Lead exported to:\n{path}")
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Business Hunter Pro", f"Export failed: {exc}")
