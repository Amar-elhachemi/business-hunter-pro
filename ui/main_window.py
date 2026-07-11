"""
ui/main_window.py
--------------------
Top-level application window. Wires together the Sidebar and the
various content views (Dashboard/Search, Saved Leads, Export, Settings,
About), handling navigation and shared window chrome.
"""

from __future__ import annotations

import customtkinter as ctk

from ui.sidebar import Sidebar
from ui.dashboard import DashboardView
from ui.saved_leads_view import SavedLeadsView
from ui.export_view import ExportView
from ui.settings_view import SettingsView
from ui.about_view import AboutView
from ui import theme
from utils import storage

APP_TITLE = "Business Hunter Pro"
WINDOW_SIZE = "1280x800"
MIN_SIZE = (1024, 640)


class MainWindow(ctk.CTk):
    def __init__(self):
        super().__init__()

        settings = storage.load_settings()
        ctk.set_appearance_mode(settings.get("appearance_mode", "dark"))
        ctk.set_default_color_theme(settings.get("color_theme", "blue"))

        self.title(APP_TITLE)
        self.geometry(WINDOW_SIZE)
        self.minsize(*MIN_SIZE)
        self.configure(fg_color=theme.APP_BG)

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # --- Sidebar --------------------------------------------------
        self.sidebar = Sidebar(self, on_navigate=self._navigate)
        self.sidebar.grid(row=0, column=0, sticky="nsw")

        # --- Content area ------------------------------------------------
        self.content_container = ctk.CTkFrame(self, fg_color="transparent")
        self.content_container.grid(row=0, column=1, sticky="nsew", padx=24, pady=20)
        self.content_container.grid_columnconfigure(0, weight=1)
        self.content_container.grid_rowconfigure(0, weight=1)

        # Instantiate views lazily but keep the Dashboard/Search one
        # persistent so search results survive tab switching.
        self.dashboard_view = DashboardView(self.content_container, app_root=self)
        self.saved_view = SavedLeadsView(self.content_container, app_root=self)
        self.export_view = ExportView(
            self.content_container, app_root=self,
            get_dashboard_results=lambda: self.dashboard_view.all_results,
        )
        self.settings_view = SettingsView(self.content_container, app_root=self)
        self.about_view = AboutView(self.content_container)

        self.views = {
            "dashboard": self.dashboard_view,
            "search": self.dashboard_view,
            "saved": self.saved_view,
            "export": self.export_view,
            "settings": self.settings_view,
            "about": self.about_view,
        }

        self._current_view = None
        self._navigate("dashboard")

    def _navigate(self, key: str) -> None:
        view = self.views.get(key)
        if view is None:
            return

        if self._current_view is not None:
            self._current_view.grid_forget()

        # Refresh dynamic views whenever they're shown.
        if view is self.saved_view:
            self.saved_view.refresh()

        view.grid(row=0, column=0, sticky="nsew")
        self._current_view = view
