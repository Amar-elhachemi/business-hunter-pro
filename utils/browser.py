"""
utils/browser.py
------------------
Small helpers around `webbrowser` + clipboard access, with graceful
fallbacks so the app never crashes if a URL is missing/malformed or the
clipboard isn't available (e.g. headless environments).
"""

from __future__ import annotations

import webbrowser


def open_url(url: str) -> bool:
    """Opens a URL in the default browser. Returns True on apparent success."""
    if not url:
        return False
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    try:
        webbrowser.open(url, new=2)
        return True
    except Exception:
        return False


def open_maps(latitude: float, longitude: float) -> bool:
    return open_url(f"https://www.google.com/maps?q={latitude},{longitude}")


def copy_to_clipboard(app, text: str) -> bool:
    """
    Copies `text` to the clipboard using the CustomTkinter/Tk root's
    built-in clipboard API (`app` is expected to be a CTk root/window).
    """
    if not text:
        return False
    try:
        app.clipboard_clear()
        app.clipboard_append(text)
        app.update()  # keeps clipboard contents after the app loses focus
        return True
    except Exception:
        return False
