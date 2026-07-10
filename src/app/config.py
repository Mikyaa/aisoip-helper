"""Typed wrapper around config.ini (parser timeout, UI theme, hotkeys, autostart)."""
from __future__ import annotations

import configparser

from . import paths


class Config:
    def __init__(self) -> None:
        self._cp = configparser.ConfigParser()
        self.reload()

    def reload(self) -> None:
        self._cp.read(paths.config_path(), encoding="utf-8")

    def save(self) -> None:
        with open(paths.config_path(), "w", encoding="utf-8") as f:
            self._cp.write(f)

    # generic helpers ------------------------------------------------------
    def get(self, section: str, key: str, fallback: str = "") -> str:
        return self._cp.get(section, key, fallback=fallback)

    def get_int(self, section: str, key: str, fallback: int = 0) -> int:
        return self._cp.getint(section, key, fallback=fallback)

    def get_bool(self, section: str, key: str, fallback: bool = False) -> bool:
        return self._cp.getboolean(section, key, fallback=fallback)

    def set(self, section: str, key: str, value) -> None:
        if not self._cp.has_section(section):
            self._cp.add_section(section)
        self._cp.set(section, key, str(value))

    # convenient named accessors ------------------------------------------
    @property
    def parser_timeout_ms(self) -> int:
        return self.get_int("parser", "timeout_ms", 30000)

    @property
    def headless(self) -> bool:
        return self.get_bool("parser", "headless", True)

    @property
    def theme(self) -> str:
        return self.get("ui", "theme", "dark")

    @property
    def text_scale(self) -> int:
        return self.get_int("ui", "text_scale", 100)

    @property
    def always_on_top(self) -> bool:
        return self.get_bool("ui", "always_on_top", False)

    @property
    def start_minimized(self) -> bool:
        return self.get_bool("ui", "start_minimized", False)

    @property
    def autostart(self) -> bool:
        return self.get_bool("system", "autostart", False)

    def hotkey(self, name: str, fallback: str) -> str:
        return self.get("hotkeys", name, fallback)

    @property
    def signature_defaults(self) -> dict:
        """Fixed org-wide signature fields — an operator only edits their own
        ФИО (see ProfileDialog); these three come from config.ini so they can
        be updated for everyone without a rebuild. Fallbacks cover configs
        written before [signature] existed."""
        return {
            "position": self.get("signature", "position",
                                  "Консультант технической поддержки АИС ОИП"),
            "phone": self.get("signature", "phone", "+7 (7172) 955-600"),
            "email": self.get("signature", "email", "support_aisoip@alseco.kz"),
        }
