"""Профиль оператора — только ФИО (автоподстановка в подпись {signature}).
Должность/телефон/e-mail — фиксированный стандарт из config.ini [signature],
здесь показаны только как справка, не редактируются (см. app/config.py)."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit, QVBoxLayout,
)


class ProfileDialog(QDialog):
    def __init__(self, profile: dict, signature_defaults: dict | None = None,
                 parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Профиль оператора")
        v = QVBoxLayout(self)

        form = QFormLayout()
        self.fio = QLineEdit(profile.get("fio", ""))
        form.addRow("ФИО:", self.fio)
        v.addLayout(form)

        defaults = signature_defaults or {}
        v.addWidget(QLabel("Стандарт подписи (фиксирован, правится в config.ini):"))
        ref = QFormLayout()
        ref.addRow("Должность:", QLabel(defaults.get("position", "")))
        ref.addRow("Телефон:", QLabel(defaults.get("phone", "")))
        ref.addRow("E-mail:", QLabel(defaults.get("email", "")))
        v.addLayout(ref)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        v.addWidget(buttons)

    def values(self) -> dict:
        return {"fio": self.fio.text()}
