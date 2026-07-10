"""Apply a QSS theme + text scale to a widget, plus the two things QSS
cannot reach: input placeholder color (QPalette) and, on Windows 11, the
DWM titlebar (system chrome outside Qt's client area)."""
from __future__ import annotations

import ctypes
import sys
from pathlib import Path

from PySide6.QtGui import QColor, QPalette

from app import paths

# QSS has no ::placeholder equivalent — Qt only exposes placeholder text
# color via QPalette.PlaceholderText (Qt 5.12+), so it's set here in code
# rather than in the .qss files. Light theme deliberately reuses the dark
# theme's text.muted (#64748B), NOT its own text.muted (#94A3B8) — the
# latter measures ~2.6:1 against a white input, too pale to read comfortably.
_PLACEHOLDER_COLOR = {
    "dark": "#64748B",
    "light": "#64748B",
}

# surface.base / text.primary per theme, used only for the DWM titlebar
# below — kept in sync with themes/*.qss (light's surface.base is nudged to
# #E9EDF3 there for panel/background separation; mirrored here so the
# titlebar matches the window body instead of the token-table default).
_SURFACE_BASE = {"dark": "#0F172A", "light": "#E9EDF3"}
_TEXT_PRIMARY = {"dark": "#F1F5F9", "light": "#0F172A"}

_DWMWA_CAPTION_COLOR = 35
_DWMWA_TEXT_COLOR = 36


def _qss_path(theme: str) -> Path:
    base = paths.bundle_dir()
    candidate = (base / "src" / "ui" / "themes" / f"{theme}.qss")
    if not candidate.exists():
        candidate = base / "ui" / "themes" / f"{theme}.qss"  # frozen layout
    return candidate


def apply_theme(widget, theme: str = "dark", text_scale: int = 100) -> None:
    qss = ""
    p = _qss_path(theme)
    if p.exists():
        qss = p.read_text(encoding="utf-8")
    # crude but effective text scale: append a font-size rule
    base_pt = round(9 * text_scale / 100, 1)
    qss += f"\n* {{ font-size: {base_pt}pt; }}\n"
    widget.setStyleSheet(qss)

    pal = widget.palette()
    pal.setColor(QPalette.PlaceholderText,
                 QColor(_PLACEHOLDER_COLOR.get(theme, _PLACEHOLDER_COLOR["dark"])))
    widget.setPalette(pal)


def _colorref(hex_color: str) -> int:
    """COLORREF is 0x00BBGGRR — the reverse byte order of #RRGGBB."""
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return (b << 16) | (g << 8) | r


def apply_titlebar_color(widget, theme: str = "dark") -> None:
    """Color the Win11 DWM titlebar to match the theme. The caption is
    painted by the OS compositor outside Qt's client area, so setStyleSheet
    can never reach it (hence the current bright-blue-on-any-theme
    titlebar). No-ops silently on Windows 10 (DWMWA_CAPTION_COLOR needs
    build 22000+) and on non-Windows. Call again whenever the theme changes
    at runtime — it does not persist across a theme switch on its own."""
    if not sys.platform.startswith("win"):
        return
    try:
        if sys.getwindowsversion().build < 22000:
            return
        import ctypes.wintypes as wintypes

        hwnd = wintypes.HWND(int(widget.winId()))
        dwmapi = ctypes.windll.dwmapi
        dwmapi.DwmSetWindowAttribute.restype = ctypes.c_long
        dwmapi.DwmSetWindowAttribute.argtypes = [
            wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
        ]
        caption = wintypes.DWORD(_colorref(_SURFACE_BASE.get(theme, _SURFACE_BASE["dark"])))
        text = wintypes.DWORD(_colorref(_TEXT_PRIMARY.get(theme, _TEXT_PRIMARY["dark"])))
        dwmapi.DwmSetWindowAttribute(hwnd, _DWMWA_CAPTION_COLOR, ctypes.byref(caption), ctypes.sizeof(caption))
        dwmapi.DwmSetWindowAttribute(hwnd, _DWMWA_TEXT_COLOR, ctypes.byref(text), ctypes.sizeof(text))
    except (OSError, AttributeError, ValueError):
        pass
