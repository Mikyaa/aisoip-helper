"""
Умный буфер обмена: следит за системным буфером и, когда туда попадает
валидный 12-значный ИИН или код документа (UUID), эмитит сигнал detected(kind, value).
Использует нативный QClipboard (без сторонних зависимостей).

Подключение (в main_window, если нужно):
    self.watcher = ClipboardWatcher()
    self.watcher.detected.connect(self._on_clip)
"""
from __future__ import annotations

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication

from core.validators import detect_kind


class ClipboardWatcher(QObject):
    detected = Signal(str, str)  # (kind, value)

    def __init__(self) -> None:
        super().__init__()
        self._clip = QApplication.clipboard()
        self._last = ""
        self._ignore_next = False
        self._clip.dataChanged.connect(self._on_change)

    def ignore_next(self) -> None:
        """Call right before the app writes to the clipboard itself (e.g. "Скопировать
        шаблон"), so that write isn't mistaken for a user copy and re-detected."""
        self._ignore_next = True

    def _on_change(self) -> None:
        text = (self._clip.text() or "").strip()
        if self._ignore_next:
            self._ignore_next = False
            self._last = text
            return
        if not text or text == self._last:
            return
        self._last = text
        kind = detect_kind(text)
        if kind:
            self.detected.emit(kind, text)
