"""
Глобальные хоткеи. Абстракция над библиотекой `keyboard`, чтобы её можно было
заменить (например на pynput) без правок остального кода. Если библиотека
недоступна или нет прав — тихо деградирует в no-op.

Хоткеи берутся из config.ini секции [hotkeys].
"""
from __future__ import annotations

from collections.abc import Callable


class HotkeyManager:
    def __init__(self) -> None:
        self._handles = []
        try:
            import keyboard  # noqa: F401
            self._kb = keyboard
            self.available = True
        except Exception:  # noqa: BLE001
            self._kb = None
            self.available = False

    def register(self, combo: str, callback: Callable[[], None]) -> None:
        if not self.available or not combo:
            return
        try:
            self._handles.append(self._kb.add_hotkey(combo, callback))
        except Exception:  # noqa: BLE001
            pass

    def clear(self) -> None:
        if self.available:
            try:
                self._kb.clear_all_hotkeys()
            except Exception:  # noqa: BLE001
                pass
        self._handles.clear()
