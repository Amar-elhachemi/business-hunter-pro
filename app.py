"""
app.py
-------
Entry point for Business Hunter Pro.

Run with:
    python app.py
"""

from __future__ import annotations

import sys
import traceback
from tkinter import messagebox

from ui.main_window import MainWindow


def main() -> None:
    try:
        app = MainWindow()
        app.mainloop()
    except Exception as exc:  # noqa: BLE001 - top-level safety net
        traceback.print_exc()
        try:
            messagebox.showerror(
                "Business Hunter Pro — Fatal Error",
                f"The application encountered an unexpected error and must close:\n\n{exc}",
            )
        except Exception:
            pass
        sys.exit(1)


if __name__ == "__main__":
    main()
