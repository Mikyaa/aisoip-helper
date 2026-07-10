"""
Path resolution for both dev runs and the packaged (--onedir) .exe.

Two roots:
  * BUNDLE_DIR  -> read-only resources shipped with the app (defaults live here).
  * DATA_DIR    -> %APPDATA%\\AISOIP-Helper — writable, user-editable configs.

On first launch we copy the *.default.* files from resources/ into DATA_DIR,
so the user (or an admin) can edit selectors/templates WITHOUT a rebuild.
"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

APP_DIR_NAME = "AISOIP-Helper"


def is_frozen() -> bool:
    """True when running from a PyInstaller build."""
    return getattr(sys, "frozen", False)


def bundle_dir() -> Path:
    """Folder that contains bundled resources (read-only)."""
    if is_frozen():
        # PyInstaller onedir: resources are next to the executable / in _MEIPASS.
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    # Dev run: project root = two levels up from this file (src/app/paths.py).
    return Path(__file__).resolve().parents[2]


def resources_dir() -> Path:
    return bundle_dir() / "src" / "resources" if not is_frozen() else bundle_dir() / "resources"


def data_dir() -> Path:
    """Writable per-user config folder; created on demand."""
    base = os.environ.get("APPDATA") or str(Path.home())
    d = Path(base) / APP_DIR_NAME
    d.mkdir(parents=True, exist_ok=True)
    (d / "logs").mkdir(exist_ok=True)
    return d


def playwright_browsers_dir() -> Path:
    """Where the bundled Chromium lives, so we don't depend on a global install."""
    return bundle_dir() / "ms-playwright"


# Canonical file locations -------------------------------------------------
def config_path() -> Path:      return data_dir() / "config.ini"
def selectors_path() -> Path:   return data_dir() / "selectors.yaml"
def templates_path() -> Path:   return data_dir() / "templates.json"
def profile_path() -> Path:     return data_dir() / "profile.json"
def rpchsi_path() -> Path:      return data_dir() / "rpchsi.json"
def logs_dir() -> Path:         return data_dir() / "logs"


_DEFAULT_MAP = {
    "config.default.ini": config_path,
    "selectors.default.yaml": selectors_path,
    "templates.default.json": templates_path,
    "rpchsi.default.json": rpchsi_path,
}


def ensure_user_files() -> None:
    """Copy factory defaults into DATA_DIR on first run (never overwrite)."""
    res = resources_dir()
    for default_name, target_fn in _DEFAULT_MAP.items():
        target = target_fn()
        src = res / default_name
        if not target.exists() and src.exists():
            shutil.copy2(src, target)


def reset_selectors() -> None:
    """Restore selectors.yaml to factory defaults (used by Settings button)."""
    src = resources_dir() / "selectors.default.yaml"
    if src.exists():
        shutil.copy2(src, selectors_path())
