"""
ui/dashboard.py
-----------------
The primary "Dashboard / Search" view: top search panel, filters,
statistics row, and a scrollable grid of result cards. All network
activity runs on a background thread via `threading` so the UI never
freezes; results are marshalled back to the main thread with
`after(0, ...)`.
"""

from __future__ import annotations

import threading
from typing import List, Optional

import customtkinter as ctk
from tkinter import messagebox

from models.business import Business
from services import osm_service
from services import google_places_service
from services import overture_service
from services.osm_service import CATEGORY_TAG_MAP, GeocodeError, OverpassError
from ui.result_card import ResultCard
from ui.stats_cards import StatsCardsRow
from ui.filters import FiltersPanel
from ui import theme
from utils import storage
from utils.exporter import export_leads

RADIUS_OPTIONS = {
    "500 m": 500, "1 km": 1000, "2 km": 2000, "3 km": 3000,
    "5 km": 5000, "10 km": 10000, "20 km": 20000, "50 km": 50000,
}

CATEGORY_OPTIONS = ["Any"] + list(CATEGORY_TAG_MAP.keys())


class DashboardView(ctk.CTkFrame):
    """Combined Dashboard + Search screen (search form + live results)."""

    def __init__(self, master, app_root, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self.app_root = app_root

        self.all_results: List[Business] = []
        self.filtered_results: List[Business] = []
        self.search_thread: Optional[threading.Thread] = None
        self.current_page = 0
        self.page_size = 25

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(4, weight=1)

        self._build_search_panel()
        self._build_status_bar()
        self._build_stats_row()
        self._build_filters()
        self._build_results_area()

        self._refresh_stats()

    # ------------------------------------------------------------------
    # Search panel
    # ------------------------------------------------------------------
    def _build_search_panel(self) -> None:
        panel = ctk.CTkFrame(self, fg_color=theme.CARD_BG, corner_radius=16,
                              border_width=1, border_color=theme.CARD_BORDER)
        panel.grid(row=0, column=0, sticky="ew", padx=4, pady=(0, 12))
        panel.grid_columnconfigure(0, weight=2)
        panel.grid_columnconfigure((1, 2), weight=1)

        title = ctk.CTkLabel(panel, text="Find Local Business Leads",
                              font=ctk.CTkFont(size=18, weight="bold"))
        title.grid(row=0, column=0, columnspan=4, sticky="w", padx=18, pady=(16, 4))

        self.location_entry = ctk.CTkEntry(panel, placeholder_text="City, address, or place (e.g. Blida, Algeria)",
                                            height=40, corner_radius=10)
        self.location_entry.grid(row=1, column=0, sticky="ew", padx=(18, 8), pady=8)
        self.location_entry.bind("<Return>", lambda _e: self._start_search())

        self.category_menu = ctk.CTkOptionMenu(panel, values=CATEGORY_OPTIONS, height=40, corner_radius=10)
        self.category_menu.set("Any")
        self.category_menu.grid(row=1, column=1, sticky="ew", padx=8, pady=8)

        self.radius_menu = ctk.CTkOptionMenu(panel, values=list(RADIUS_OPTIONS.keys()), height=40, corner_radius=10)
        self.radius_menu.set("3 km")
        self.radius_menu.grid(row=1, column=2, sticky="ew", padx=8, pady=8)

        self.search_btn = ctk.CTkButton(panel, text="🔍 Search", height=40, corner_radius=10,
                                         fg_color=theme.ACCENT, hover_color=theme.ACCENT_HOVER,
                                         command=self._start_search)
        self.search_btn.grid(row=1, column=3, sticky="ew", padx=(8, 18), pady=8)

        checks_row = ctk.CTkFrame(panel, fg_color="transparent")
        checks_row.grid(row=2, column=0, columnspan=4, sticky="ew", padx=18, pady=(0, 14))

        self.google_enrich_var = ctk.BooleanVar(value=False)
        self.overture_enrich_var = ctk.BooleanVar(value=False)

        # "No website only" / "Has phone" already live in the Filters panel
        # below - this row previously duplicated that exact same filtering
        # with its own separate checkboxes, which is why it got crowded
        # enough to overflow off-screen. Only the two enrichment toggles
        # belong here; quick result filters have one home now, not two.
        ctk.CTkCheckBox(checks_row, text="🌐 Enrich with Google ratings (your API key, paid)",
                         variable=self.google_enrich_var).pack(side="left", padx=(0, 24))
        ctk.CTkCheckBox(checks_row, text="🗺️ Include Overture Maps (free)",
                         variable=self.overture_enrich_var).pack(side="left")

    # ------------------------------------------------------------------
    # Status bar (progress / errors)
    # ------------------------------------------------------------------
    def _build_status_bar(self) -> None:
        self.status_label = ctk.CTkLabel(self, text="", font=ctk.CTkFont(size=12),
                                          text_color=theme.TEXT_MUTED, anchor="w")
        self.status_label.grid(row=1, column=0, sticky="ew", padx=8, pady=(0, 8))

    def _set_status(self, text: str) -> None:
        self.status_label.configure(text=text)

    # ------------------------------------------------------------------
    def _build_stats_row(self) -> None:
        self.stats_row = StatsCardsRow(self)
        self.stats_row.grid(row=2, column=0, sticky="ew", padx=4, pady=(0, 12))

    def _build_filters(self) -> None:
        self.filters_panel = FiltersPanel(self, on_change=self._apply_filters)
        self.filters_panel.grid(row=3, column=0, sticky="ew", padx=4, pady=(0, 12))

    # ------------------------------------------------------------------
    # Results area
    # ------------------------------------------------------------------
    def _build_results_area(self) -> None:
        self.results_scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.results_scroll.grid(row=4, column=0, sticky="nsew", padx=4, pady=(0, 4))
        self.results_scroll.grid_columnconfigure(0, weight=1)

        self.empty_label = ctk.CTkLabel(
            self.results_scroll,
            text="No results yet. Enter a location above and click Search to find leads.",
            font=ctk.CTkFont(size=13), text_color=theme.TEXT_FAINT,
        )
        self.empty_label.grid(row=0, column=0, pady=40)

        self.pager_row = ctk.CTkFrame(self, fg_color="transparent")
        self.pager_row.grid(row=5, column=0, sticky="ew", padx=4, pady=(4, 0))
        self.prev_btn = ctk.CTkButton(self.pager_row, text="← Prev", width=90, height=30,
                                       command=self._prev_page, state="disabled")
        self.prev_btn.pack(side="left")
        self.page_label = ctk.CTkLabel(self.pager_row, text="", font=ctk.CTkFont(size=12),
                                        text_color=theme.TEXT_MUTED)
        self.page_label.pack(side="left", expand=True)
        self.next_btn = ctk.CTkButton(self.pager_row, text="Next →", width=90, height=30,
                                       command=self._next_page, state="disabled")
        self.next_btn.pack(side="right")

    # ------------------------------------------------------------------
    # Search orchestration (threaded)
    # ------------------------------------------------------------------
    def _start_search(self) -> None:
        location = self.location_entry.get().strip()
        if not location:
            messagebox.showwarning("Business Hunter Pro", "Please enter a location to search.")
            return

        category = self.category_menu.get()
        radius_m = RADIUS_OPTIONS.get(self.radius_menu.get(), 3000)
        use_google = self.google_enrich_var.get()
        use_overture = self.overture_enrich_var.get()

        if use_google:
            settings = storage.load_settings()
            if not settings.get("google_api_key", "").strip():
                messagebox.showwarning(
                    "Business Hunter Pro",
                    "Add a Google Places API key in Settings first, or uncheck "
                    "'Enrich top leads with real Google ratings' to search without it.",
                )
                return

        self.search_btn.configure(state="disabled", text="Searching...")
        self._set_status("Starting search...")

        self.search_thread = threading.Thread(
            target=self._run_search_worker, args=(location, category, radius_m, use_google, use_overture),
            daemon=True,
        )
        self.search_thread.start()

    def _run_search_worker(
        self, location: str, category: str, radius_m: int, use_google: bool, use_overture: bool,
    ) -> None:
        def on_status(msg: str) -> None:
            self.after(0, self._set_status, msg)

        try:
            businesses, origin, total_found = osm_service.search_businesses(
                location, category, radius_m, on_status=on_status
            )

            overture_warning = None
            if use_overture:
                on_status("Checking Overture Maps for additional leads...")
                overture_results, overture_error = overture_service.search_overture_places(
                    origin.lat, origin.lon, radius_m, category
                )
                if overture_error:
                    overture_warning = overture_error
                elif overture_results:
                    before_count = len(businesses)
                    businesses = overture_service.merge_new_businesses(businesses, overture_results)
                    added = len(businesses) - before_count
                    on_status(f"Overture Maps added {added} new lead(s) OSM didn't have.")
                    for b in businesses:
                        b.compute_distance_from(origin.lat, origin.lon)

            google_warning = None
            if use_google and businesses:
                settings = storage.load_settings()
                api_key = settings.get("google_api_key", "").strip()
                limit = settings.get("google_enrich_limit", 20)

                def on_google_progress(done: int, total: int) -> None:
                    on_status(f"Fetching real Google ratings ({done}/{total})...")

                enriched_count, fatal_error = google_places_service.enrich_businesses_with_google(
                    api_key, businesses, limit=limit, on_progress=on_google_progress,
                )
                if fatal_error:
                    google_warning = fatal_error
                businesses.sort(key=lambda b: (-b.lead_score, b.distance_km))

            self.after(0, self._on_search_success, businesses, origin.display_name, total_found,
                       google_warning, overture_warning)
        except GeocodeError as exc:
            self.after(0, self._on_search_error, str(exc))
        except OverpassError as exc:
            self.after(0, self._on_search_error, f"Search service unavailable: {exc}")
        except Exception as exc:  # noqa: BLE001 - never crash the UI
            self.after(0, self._on_search_error, f"Unexpected error: {exc}")

    def _on_search_success(
        self, businesses: List[Business], location_name: str, total_found: int,
        google_warning: Optional[str] = None, overture_warning: Optional[str] = None,
    ) -> None:
        saved_ids = {b.id for b in storage.load_saved_leads()}
        for b in businesses:
            b.saved = b.id in saved_ids

        self.all_results = businesses
        if total_found > len(businesses):
            self._set_status(
                f"Showing top {len(businesses)} of {total_found} results found near {location_name}, "
                f"sorted by lead score. Narrow your radius or category to see more targeted results."
            )
        else:
            self._set_status(f"Found {len(businesses)} businesses near {location_name}.")
        self.search_btn.configure(state="normal", text="🔍 Search")
        self._apply_filters()

        if google_warning:
            messagebox.showwarning("Google Places API", google_warning)
        if overture_warning:
            messagebox.showwarning("Overture Maps", overture_warning)

    def _on_search_error(self, message: str) -> None:
        self._set_status("Search failed.")
        self.search_btn.configure(state="normal", text="🔍 Search")
        messagebox.showerror("Business Hunter Pro — Search Error", message)

    # ------------------------------------------------------------------
    # Filtering + rendering
    # ------------------------------------------------------------------
    def _apply_filters(self) -> None:
        results = self.filters_panel.apply(self.all_results)
        results = sorted(results, key=lambda b: (-b.lead_score, b.distance_km))
        self.filtered_results = results
        self.current_page = 0
        self._render_results()
        self._refresh_stats()

    def _total_pages(self) -> int:
        if not self.filtered_results:
            return 1
        return max(1, (len(self.filtered_results) + self.page_size - 1) // self.page_size)

    def _prev_page(self) -> None:
        if self.current_page > 0:
            self.current_page -= 1
            self._render_results()

    def _next_page(self) -> None:
        if self.current_page < self._total_pages() - 1:
            self.current_page += 1
            self._render_results()

    def _render_results(self) -> None:
        for widget in self.results_scroll.winfo_children():
            widget.destroy()

        if not self.filtered_results:
            self.empty_label = ctk.CTkLabel(
                self.results_scroll,
                text="No results match your filters yet.",
                font=ctk.CTkFont(size=13), text_color=theme.TEXT_FAINT,
            )
            self.empty_label.grid(row=0, column=0, pady=40)
            self.page_label.configure(text="")
            self.prev_btn.configure(state="disabled")
            self.next_btn.configure(state="disabled")
            return

        # Only build widgets for the current page - rendering all 200
        # possible results as full cards at once is what actually caused
        # UI lag on large searches, not the data volume itself.
        total_pages = self._total_pages()
        start = self.current_page * self.page_size
        end = start + self.page_size
        page_items = self.filtered_results[start:end]

        # Scroll back to the top of the list on every page change - CTk's
        # scrollable frame otherwise keeps whatever scroll offset the
        # previous page had, which looks broken after a page flip.
        try:
            self.results_scroll._parent_canvas.yview_moveto(0)
        except Exception:
            pass

        for i, business in enumerate(page_items):
            card = ResultCard(
                self.results_scroll, business, self.app_root,
                on_save_toggle=self._on_save_toggle,
                on_export=self._on_export_single,
            )
            card.grid(row=i, column=0, sticky="ew", padx=4, pady=6)

        self.page_label.configure(
            text=f"Page {self.current_page + 1} of {total_pages}  •  "
                 f"{len(self.filtered_results)} result(s) total"
        )
        self.prev_btn.configure(state="normal" if self.current_page > 0 else "disabled")
        self.next_btn.configure(state="normal" if self.current_page < total_pages - 1 else "disabled")

    def _refresh_stats(self) -> None:
        saved_count = len(storage.load_saved_leads())
        self.stats_row.update_stats(self.filtered_results or self.all_results, saved_count)

    # ------------------------------------------------------------------
    # Save / export callbacks (delegated from ResultCard)
    # ------------------------------------------------------------------
    def _on_save_toggle(self, business: Business) -> None:
        if business.saved:
            storage.add_saved_lead(business)
        else:
            storage.remove_saved_lead(business.id)
        self._refresh_stats()

    def _on_export_single(self, business: Business) -> None:
        settings = storage.load_settings()
        try:
            path = export_leads([business], settings["export_folder"],
                                 filename_base=f"lead_{business.id}", fmt="csv")
            messagebox.showinfo("Business Hunter Pro", f"Lead exported to:\n{path}")
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Business Hunter Pro", f"Export failed: {exc}")
