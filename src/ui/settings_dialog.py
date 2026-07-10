"""
Настройки: тема, масштаб текста, таймаут парсера, автозапуск, авто-копирование,
кнопки «Открыть папку конфигов» и «Сбросить селекторы к заводским».
"""
from __future__ import annotations

import os
import subprocess
import sys

from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QPushButton,
    QSpinBox, QVBoxLayout,
)

from app import paths
from app.config import Config


class SettingsDialog(QDialog):
    def __init__(self, cfg: Config, parent=None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self.setWindowTitle("Настройки")
        v = QVBoxLayout(self)
        form = QFormLayout()

        self.theme = QComboBox()
        self.theme.addItems(["dark", "light"])
        self.theme.setCurrentText(cfg.theme)
        form.addRow("Тема:", self.theme)

        self.scale = QSpinBox()
        self.scale.setRange(80, 160)
        self.scale.setValue(cfg.text_scale)
        self.scale.setSuffix(" %")
        form.addRow("Масштаб текста:", self.scale)

        self.timeout = QSpinBox()
        self.timeout.setRange(5000, 120000)
        self.timeout.setSingleStep(1000)
        self.timeout.setValue(cfg.parser_timeout_ms)
        self.timeout.setSuffix(" мс")
        form.addRow("Таймаут парсера:", self.timeout)

        self.autostart = QCheckBox("Запускать вместе с Windows")
        self.autostart.setChecked(cfg.autostart)
        form.addRow(self.autostart)

        self.autocopy = QCheckBox("Авто-копировать готовый ответ")
        self.autocopy.setChecked(cfg.get_bool("ui", "autocopy", False))
        form.addRow(self.autocopy)
        v.addLayout(form)

        btn_folder = QPushButton("Открыть папку конфигов")
        btn_folder.clicked.connect(self._open_folder)
        v.addWidget(btn_folder)
        btn_reset = QPushButton("Сбросить селекторы к заводским")
        btn_reset.clicked.connect(paths.reset_selectors)
        v.addWidget(btn_reset)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        v.addWidget(buttons)

    def _save(self) -> None:
        self.cfg.set("ui", "theme", self.theme.currentText())
        self.cfg.set("ui", "text_scale", self.scale.value())
        self.cfg.set("ui", "autocopy", str(self.autocopy.isChecked()).lower())
        self.cfg.set("parser", "timeout_ms", self.timeout.value())
        self.cfg.set("system", "autostart", str(self.autostart.isChecked()).lower())
        self.cfg.save()
        self._apply_autostart(self.autostart.isChecked())
        self.accept()

    def _open_folder(self) -> None:
        path = str(paths.data_dir())
        if sys.platform.startswith("win"):
            os.startfile(path)  # noqa: pyright
        else:
            subprocess.Popen(["xdg-open", path])

    def _apply_autostart(self, enable: bool) -> None:
        """Windows autostart via HKCU\\...\\Run (no external deps)."""
        if not sys.platform.startswith("win"):
            return
        try:
            import winreg
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                 r"Software\Microsoft\Windows\CurrentVersion\Run",
                                 0, winreg.KEY_SET_VALUE)
            name = "AISOIP-Helper"
            if enable:
                winreg.SetValueEx(key, name, 0, winreg.REG_SZ, f'"{sys.executable}"')
            else:
                try:
                    winreg.DeleteValue(key, name)
                except FileNotFoundError:
                    pass
            winreg.CloseKey(key)
        except OSError:
            pass
