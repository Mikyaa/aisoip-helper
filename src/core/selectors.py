"""
Loads selectors.yaml — the single source of truth for site URLs and CSS
selectors. Editing this file (in %APPDATA%) survives the app without a
rebuild, which is our main defense against the site changing its markup.
"""
from __future__ import annotations

import yaml

from app import paths


class Selectors:
    def __init__(self) -> None:
        self._data: dict = {}
        self.reload()

    def reload(self) -> None:
        p = paths.selectors_path()
        if p.exists():
            self._data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}

    def section(self, name: str) -> dict:
        return self._data.get(name, {})

    def get(self, section: str, key: str, default: str = "") -> str:
        return self.section(section).get(key, default)
