"""
Компактный мини-режим (плавающий виджет) из дизайна:
поле «ИИН / Код», кнопка поиска, статус, «Скопировать ответ», разворот в
полное окно. Frameless + always-on-top, перетаскивается мышью.

Status label mirrors main_window's search lifecycle via its
search_started/search_done/search_error signals — no parsing logic here,
just a thinner readout of the same search main.on_search() already runs.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, QPoint
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget,
)


class MiniWindow(QWidget):
    def __init__(self, main_window) -> None:
        super().__init__()
        self.main = main_window
        self._drag = None
        self.setWindowTitle("АИС Помощник (Мини)")
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setFixedWidth(360)

        outer = QVBoxLayout(self)
        row = QHBoxLayout()
        self.input = QLineEdit()
        self.input.setPlaceholderText("ИИН / Код…")
        self.input.returnPressed.connect(self._search)
        btn_search = QPushButton("🔍")
        btn_search.clicked.connect(self._search)
        btn_copy = QPushButton("Скопировать ответ")
        btn_copy.clicked.connect(self._copy_last)
        btn_expand = QPushButton("⤢")
        btn_expand.clicked.connect(self._expand)
        for w in (self.input, btn_search, btn_copy, btn_expand):
            row.addWidget(w)
        outer.addLayout(row)

        self.status = QLabel("")
        outer.addWidget(self.status)

        self.main.search_started.connect(self._on_search_started)
        self.main.search_done.connect(self._on_search_done)
        self.main.search_error.connect(self._on_search_error)

    def _search(self) -> None:
        text = self.input.text().strip()
        # main.on_search() does its own shape-based routing (ИИН vs doc
        # code vs "unrecognized") — no need to classify here too.
        self.main.search_input.setText(text)
        self.main.on_search()

    def _on_search_started(self) -> None:
        self.status.setText("Статус: формируется…")

    def _on_search_done(self) -> None:
        self.status.setText("Статус: готово")

    def _on_search_error(self, msg: str) -> None:
        self.status.setText("Статус: " + msg)

    def _copy_last(self) -> None:
        self.main._copy(self.main.search_answer.toPlainText())

    def _expand(self) -> None:
        self.main.show()
        self.close()

    # draggable frameless window
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag is not None and e.buttons() & Qt.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, _e):
        self._drag = None
