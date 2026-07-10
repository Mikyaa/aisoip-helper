"""
Редактор шаблонов: дерево «Тема → Подтема → под-подтема», редактор текста,
кнопки + Тема / + Подтема / Сохранить / Удалить и Импорт/Экспорт JSON.
"""
from __future__ import annotations

import uuid

from PySide6.QtWidgets import (
    QFileDialog, QHBoxLayout, QLabel, QPushButton, QTextEdit, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget, QInputDialog,
)

from core.templates import Subtopic, TemplateStore, Theme


class TemplateEditor(QWidget):
    def __init__(self, store: TemplateStore) -> None:
        super().__init__()
        self.store = store

        root = QHBoxLayout(self)

        left = QVBoxLayout()
        left.addWidget(QLabel("Выбор / система шаблонов:"))
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.currentItemChanged.connect(self._on_select)
        left.addWidget(self.tree, 1)
        io_row = QHBoxLayout()
        btn_exp = QPushButton("Экспорт")
        btn_exp.clicked.connect(self._export)
        btn_imp = QPushButton("Импорт")
        btn_imp.clicked.connect(self._import)
        io_row.addWidget(btn_exp)
        io_row.addWidget(btn_imp)
        left.addLayout(io_row)
        root.addLayout(left, 2)

        mid = QVBoxLayout()
        self.body = QTextEdit()
        mid.addWidget(self.body, 1)
        root.addLayout(mid, 3)

        right = QVBoxLayout()
        for label, slot in [("+ Тема", self._add_theme), ("+ Подтема", self._add_sub),
                            ("Сохранить", self._save), ("Удалить", self._delete)]:
            b = QPushButton(label)
            b.clicked.connect(slot)
            right.addWidget(b)
        right.addStretch(1)
        root.addLayout(right, 1)

        self._reload_tree()

    # ---- tree <-> store --------------------------------------------------
    def _reload_tree(self) -> None:
        self.tree.clear()
        for theme in self.store.themes:
            t_item = QTreeWidgetItem([theme.title])
            t_item.setData(0, 0x0100, ("theme", theme.id))
            self._add_children(t_item, theme.subtopics)
            self.tree.addTopLevelItem(t_item)
        self.tree.expandAll()

    def _add_children(self, parent_item, subs) -> None:
        for sub in subs:
            item = QTreeWidgetItem([sub.title])
            item.setData(0, 0x0100, ("sub", sub.id))
            self._add_children(item, sub.children)
            parent_item.addChild(item)

    def _on_select(self, current, _prev) -> None:
        sub = self._current_sub()
        self.body.setPlainText(sub.body if sub else "")

    # ---- lookups ---------------------------------------------------------
    def _current_meta(self):
        item = self.tree.currentItem()
        return item.data(0, 0x0100) if item else None

    def _current_sub(self) -> Subtopic | None:
        meta = self._current_meta()
        if not meta or meta[0] != "sub":
            return None
        return self._find_sub(meta[1])

    def _find_sub(self, sub_id, subs=None):
        subs = subs if subs is not None else [s for t in self.store.themes for s in t.subtopics]
        for s in subs:
            if s.id == sub_id:
                return s
            found = self._find_sub(sub_id, s.children)
            if found:
                return found
        return None

    def _find_theme(self, theme_id):
        return next((t for t in self.store.themes if t.id == theme_id), None)

    # ---- actions ---------------------------------------------------------
    def _add_theme(self) -> None:
        title, ok = QInputDialog.getText(self, "Новая тема", "Название темы:")
        if ok and title:
            self.store.themes.append(Theme(id=uuid.uuid4().hex[:8], title=title))
            self.store.save(); self._reload_tree()

    def _add_sub(self) -> None:
        meta = self._current_meta()
        if not meta:
            return
        title, ok = QInputDialog.getText(self, "Новая подтема", "Название подтемы:")
        if not (ok and title):
            return
        new = Subtopic(id=uuid.uuid4().hex[:8], title=title)
        if meta[0] == "theme":
            self._find_theme(meta[1]).subtopics.append(new)
        else:
            self._find_sub(meta[1]).children.append(new)
        self.store.save(); self._reload_tree()

    def _save(self) -> None:
        sub = self._current_sub()
        if sub:
            sub.body = self.body.toPlainText()
            self.store.save()

    def _delete(self) -> None:
        meta = self._current_meta()
        if not meta:
            return
        if meta[0] == "theme":
            self.store.themes = [t for t in self.store.themes if t.id != meta[1]]
        else:
            self._remove_sub(meta[1])
        self.store.save(); self._reload_tree()

    def _remove_sub(self, sub_id, subs=None) -> bool:
        if subs is None:
            for t in self.store.themes:
                t.subtopics = [s for s in t.subtopics if s.id != sub_id]
                for s in t.subtopics:
                    self._remove_sub(sub_id, s.children)
            return True
        subs[:] = [s for s in subs if s.id != sub_id]
        for s in subs:
            self._remove_sub(sub_id, s.children)
        return True

    def _export(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Экспорт шаблонов", "templates.json",
                                              "JSON (*.json)")
        if path:
            self.store.export_to(path)

    def _import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Импорт шаблонов", "", "JSON (*.json)")
        if path:
            self.store.import_from(path, merge=True)
            self._reload_tree()
