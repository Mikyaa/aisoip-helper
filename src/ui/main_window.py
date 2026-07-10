"""
Main window — 2-tab layout:
  1. Поиск (единое поле — роутится по форме ввода: 12 цифр -> ИИН,
     UUID-код -> документ; see on_search())
  2. Мои шаблоны (просмотр/копирование готовых шаблонов; редактор
     TemplateEditor встроен как второй режим этой же вкладки, переключается
     кнопкой «Редактор», см. _build_my_templates_tab())

Plus the persistent footer: «Поверх всех окон» toggle + «Настройки», an
always-on-top pin, and a mini-mode launcher.
"""
from __future__ import annotations

import json

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox,
    QPushButton, QStackedWidget, QSystemTrayIcon, QTabWidget, QTextEdit,
    QVBoxLayout, QWidget,
)

from app import paths
from app.config import Config
from app.constants import (
    APP_NAME, APP_VERSION, BRANCH_DOC_INVALID, BRANCH_DOC_VALID,
    BRANCH_HAS_ARREST, BRANCH_NO_ARREST,
)
from core.rpchsi import RpchsiDirectory
from core.selectors import Selectors
from core.session import HistoryEntry, SessionHistory
from core.templates import TemplateStore
from core.validators import DEFAULT_DOC_CODE_RE, is_valid_doc_code, is_valid_iin
from ui.clipboard_watcher import ClipboardWatcher
from ui.hotkeys import HotkeyManager
from ui.template_editor import TemplateEditor
from ui.themes import apply_theme, apply_titlebar_color
from ui.worker import SearchWorker, run_in_thread


class _ClipboardHintBanner(QWidget):
    """Small dismissible popup: «Похоже, скопирован ИИН» + «Проверить» button."""

    def __init__(self, parent: QWidget, kind: str, value: str, on_accept) -> None:
        super().__init__(parent, Qt.ToolTip | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_DeleteOnClose)

        label = "Похоже, скопирован ИИН" if kind == "iin" else "Похоже, скопирован код документа"
        row = QHBoxLayout(self)
        row.addWidget(QLabel(label))
        btn_check = QPushButton("Проверить")
        btn_check.clicked.connect(lambda: (on_accept(kind, value), self.close()))
        row.addWidget(btn_check)
        btn_dismiss = QPushButton("×")
        btn_dismiss.setFixedWidth(24)
        btn_dismiss.clicked.connect(self.close)
        row.addWidget(btn_dismiss)

        QTimer.singleShot(6000, self.close)

    def show_near_corner(self) -> None:
        screen = self.screen().availableGeometry() if self.screen() else None
        self.adjustSize()
        if screen is not None:
            self.move(screen.right() - self.width() - 16, screen.bottom() - self.height() - 16)
        self.show()


class MainWindow(QMainWindow):
    # `keyboard` fires callbacks from its own hook thread; these signals
    # marshal them onto the Qt main thread (cross-thread emit -> queued).
    _hotkey_search_iin = Signal()
    _hotkey_copy_answer = Signal()
    _hotkey_toggle_mini = Signal()

    # Search lifecycle — QLabel has no textChanged signal, so search_status
    # can't be "subscribed to" directly. These let MiniWindow show its own
    # simplified status (формируется…/готово/error text) without touching
    # any parsing/worker code — see _search_iin/_search_doc/_on_*_done/_on_fail.
    search_started = Signal()
    search_done = Signal()
    search_error = Signal(str)

    def __init__(self, cfg: Config) -> None:
        super().__init__()
        self.cfg = cfg
        self.selectors = Selectors()
        self.templates = TemplateStore()
        self.rpchsi = RpchsiDirectory()
        self.history = SessionHistory()
        self.profile = self._load_profile()
        self._thread = None
        self._mini = None

        self.setWindowTitle(f"{APP_NAME} (v{APP_VERSION})")
        self.resize(560, 720)
        icon_path = paths.resources_dir() / "app.ico"
        self._icon = QIcon(str(icon_path)) if icon_path.exists() else QIcon()
        self.setWindowIcon(self._icon)

        apply_theme(self, cfg.theme, cfg.text_scale)
        self._apply_always_on_top(cfg.always_on_top, show=False)

        root = QWidget()
        layout = QVBoxLayout(root)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_search_tab(), "1. Поиск")
        self.tabs.addTab(self._build_my_templates_tab(), "2. Мои шаблоны")
        layout.addWidget(self.tabs)
        layout.addWidget(self._build_history_panel())
        layout.addLayout(self._build_footer())
        self.setCentralWidget(root)

        self.hotkeys = HotkeyManager()
        self._register_hotkeys()

        self._clip_hint = None
        self.clipboard_watcher = ClipboardWatcher()
        self.clipboard_watcher.detected.connect(self._on_clipboard_detected)

        self._build_tray()

        if not self.profile.get("fio", "").strip():
            QTimer.singleShot(0, self.open_profile)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        # DWM titlebar color is set post-show (see themes.py) and needs
        # re-applying every time the window becomes visible again — a tray
        # restore is a fresh show, not a continuation of the first one.
        apply_titlebar_color(self, self.cfg.theme)

    # ---- System tray ---------------------------------------------------
    def _build_tray(self) -> None:
        self.tray = QSystemTrayIcon(self._icon, self)
        self.tray.setToolTip(APP_NAME)

        menu = QMenu()
        menu.addAction("Показать").triggered.connect(self._restore_from_tray)
        menu.addAction("Мини-режим").triggered.connect(self.open_mini_mode)
        menu.addSeparator()
        menu.addAction("Выход").triggered.connect(self._quit_app)
        self.tray.setContextMenu(menu)

        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self._restore_from_tray()

    def _restore_from_tray(self) -> None:
        if self._mini is not None and self._mini.isVisible():
            self._mini.close()
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def minimize_to_tray(self) -> None:
        self.hide()
        self.tray.showMessage(
            APP_NAME, "Свёрнуто в трей. Дважды кликните по иконке, чтобы вернуть окно.",
            QSystemTrayIcon.MessageIcon.Information, 3000)

    def _quit_app(self) -> None:
        self.tray.hide()
        from PySide6.QtWidgets import QApplication
        QApplication.instance().quit()

    # ---- Smart clipboard ---------------------------------------------------
    def _on_clipboard_detected(self, kind: str, value: str) -> None:
        if self._clip_hint is not None:
            self._clip_hint.close()
        self._clip_hint = _ClipboardHintBanner(self, kind, value, self._accept_clipboard_hint)
        self._clip_hint.show_near_corner()

    def _accept_clipboard_hint(self, kind: str, value: str) -> None:
        self.show()
        self.raise_()
        self.activateWindow()
        self.tabs.setCurrentIndex(0)
        self.search_input.setText(value)
        self.on_search()

    # ---- Global hotkeys ---------------------------------------------------
    def _register_hotkeys(self) -> None:
        self._hotkey_search_iin.connect(self._on_hotkey_search_iin)
        self._hotkey_copy_answer.connect(self._on_hotkey_copy_answer)
        self._hotkey_toggle_mini.connect(self._on_hotkey_toggle_mini)

        self.hotkeys.register(self.cfg.hotkey("search_iin", "ctrl+alt+s"),
                               self._hotkey_search_iin.emit)
        self.hotkeys.register(self.cfg.hotkey("copy_answer", "ctrl+alt+c"),
                               self._hotkey_copy_answer.emit)
        self.hotkeys.register(self.cfg.hotkey("toggle_mini", "ctrl+alt+m"),
                               self._hotkey_toggle_mini.emit)

    def _on_hotkey_search_iin(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()
        self.tabs.setCurrentIndex(0)
        self.search_input.setFocus()
        self.on_search()

    def _on_hotkey_copy_answer(self) -> None:
        idx = self.tabs.currentIndex()
        if idx == 0:
            self._copy(self.search_answer.toPlainText())
        elif idx == 1:
            self._copy(self.tpl_preview.toPlainText())

    def _on_hotkey_toggle_mini(self) -> None:
        if self._mini is not None and self._mini.isVisible():
            self._mini.close()
            self.show()
        else:
            self.open_mini_mode()

    # ---- Tab 1: unified search (ИИН or document code) --------------------
    def _build_search_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.addWidget(QLabel("ИИН/БИН (12 цифр) или код документа:"))
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("ИИН (12 цифр) или код документа…")
        self.search_input.returnPressed.connect(self.on_search)
        v.addWidget(self.search_input)

        row = QHBoxLayout()
        self.btn_search = QPushButton("Сформировать ответ")
        self.btn_search.setProperty("accent", True)
        self.btn_search.clicked.connect(self.on_search)
        btn_clear = QPushButton("Очистить")
        btn_clear.clicked.connect(lambda: (self.search_input.clear(), self.search_status.clear(),
                                           self.search_answer.clear()))
        row.addWidget(self.btn_search)
        row.addWidget(btn_clear)
        v.addLayout(row)

        self.search_status = QLabel("")
        v.addWidget(self.search_status)
        v.addWidget(QLabel("Сгенерированный шаблон ответа:"))
        self.search_answer = QTextEdit()
        v.addWidget(self.search_answer, 1)

        btn_copy = QPushButton("Скопировать шаблон")
        btn_copy.clicked.connect(lambda: self._copy(self.search_answer.toPlainText()))
        v.addWidget(btn_copy)
        return w

    # ---- Tab 2: my templates (quick picker + embedded editor) -----------
    def _build_my_templates_tab(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)

        toggle_row = QHBoxLayout()
        toggle_row.addWidget(QLabel("Собственные шаблоны:"))
        toggle_row.addStretch(1)
        self.btn_toggle_editor = QPushButton("Редактор")
        self.btn_toggle_editor.clicked.connect(self._toggle_template_editor)
        toggle_row.addWidget(self.btn_toggle_editor)
        v.addLayout(toggle_row)

        self.tpl_stack = QStackedWidget()
        v.addWidget(self.tpl_stack, 1)

        # Mode 0: view/preview/copy (the original "Мои шаблоны" tab)
        view = QWidget()
        vv = QVBoxLayout(view)
        self.tpl_combo = QComboBox()
        self._reload_template_combo()
        self.tpl_combo.currentIndexChanged.connect(self._on_pick_template)
        vv.addWidget(self.tpl_combo)
        self.tpl_preview = QTextEdit()
        vv.addWidget(self.tpl_preview, 1)
        btn_copy = QPushButton("Скопировать ответ")
        btn_copy.clicked.connect(lambda: self._copy(self.tpl_preview.toPlainText()))
        vv.addWidget(btn_copy)
        self.tpl_stack.addWidget(view)

        # Mode 1: the unmodified TemplateEditor — same widget, new home.
        self.template_editor = TemplateEditor(self.templates)
        self.tpl_stack.addWidget(self.template_editor)

        return w

    def _toggle_template_editor(self) -> None:
        if self.tpl_stack.currentIndex() == 1:
            self.tpl_stack.setCurrentIndex(0)
            self.btn_toggle_editor.setText("Редактор")
            self._reload_template_combo()  # pick up anything just edited/added
        else:
            self.tpl_stack.setCurrentIndex(1)
            self.btn_toggle_editor.setText("Просмотр")

    def _reload_template_combo(self) -> None:
        self.tpl_combo.clear()
        self._combo_bodies = []
        for theme in self.templates.themes:
            for sub in theme.subtopics:
                self.tpl_combo.addItem(f"{theme.title} → {sub.title}")
                self._combo_bodies.append(sub.body)

    def _on_pick_template(self, idx: int) -> None:
        if 0 <= idx < len(self._combo_bodies):
            text = self.templates.render(self._combo_bodies[idx], profile=self.profile,
                                         signature_defaults=self.cfg.signature_defaults)
            self.tpl_preview.setPlainText(text)

    # ---- Session history panel --------------------------------------------
    def _build_history_panel(self) -> QWidget:
        box = QGroupBox("История сессии (только в памяти, до 10 записей)")
        v = QVBoxLayout(box)
        self.history_list = QListWidget()
        self.history_list.setMaximumHeight(120)
        self.history_list.itemClicked.connect(self._on_history_item_clicked)
        v.addWidget(self.history_list)
        return box

    def _refresh_history_panel(self) -> None:
        self.history_list.clear()
        for entry in self.history.items():
            kind_label = "ИИН" if entry.kind == "iin" else "Код"
            text = f"{kind_label} {entry.masked()} — {self._branch_label(entry.result_branch)}"
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, entry.answer)
            self.history_list.addItem(item)

    def _on_history_item_clicked(self, item: QListWidgetItem) -> None:
        self._copy(item.data(Qt.UserRole) or "")

    @staticmethod
    def _format_si_list(details: list[dict]) -> str:
        """[СПИСОК СИ]: one entry per unique ФИО across all «Да»-rows. A single
        СИ can still have several distinct phone numbers across rows (e.g. an
        arrest on bank accounts + an arrest on property, same СИ) — those are
        joined on the SAME line, not split into duplicate ФИО entries. A
        single СИ renders as one line; several distinct СИ as a numbered list."""
        order: list[str] = []
        phones_by_fio: dict[str, list[str]] = {}
        for d in details:
            fio = (d.get("si_fio") or "").strip()
            phone = (d.get("si_phone") or "").strip()
            if fio not in phones_by_fio:
                phones_by_fio[fio] = []
                order.append(fio)
            if phone and phone not in phones_by_fio[fio]:
                phones_by_fio[fio].append(phone)

        if not order:
            return "ФИО СИ: —\nТелефон СИ: —"
        if len(order) == 1:
            fio = order[0]
            phones = ", ".join(phones_by_fio[fio]) or "—"
            return f"ФИО СИ: {fio}, телефон: {phones}"
        return "\n".join(
            f"{i}. ФИО СИ: {fio}, телефон: {', '.join(phones_by_fio[fio]) or '—'}"
            for i, fio in enumerate(order, start=1)
        )

    @staticmethod
    def _branch_label(branch: str) -> str:
        return {
            BRANCH_NO_ARREST: "арестов не найдено",
            BRANCH_HAS_ARREST: "найдено исполнительное производство",
            BRANCH_DOC_VALID: "документ действителен",
            BRANCH_DOC_INVALID: "документ не найден",
        }.get(branch, branch)

    # ---- Footer ----------------------------------------------------------
    def _build_footer(self) -> QHBoxLayout:
        row = QHBoxLayout()
        self.chk_top = QCheckBox("Поверх всех окон")
        self.chk_top.setChecked(self.cfg.always_on_top)
        self.chk_top.toggled.connect(self._apply_always_on_top)
        btn_tray = QPushButton("Свернуть в трей")
        btn_tray.clicked.connect(self.minimize_to_tray)
        btn_mini = QPushButton("Мини-режим")
        btn_mini.clicked.connect(self.open_mini_mode)
        btn_profile = QPushButton("Профиль")
        btn_profile.clicked.connect(self.open_profile)
        btn_settings = QPushButton("Настройки")
        btn_settings.clicked.connect(self.open_settings)
        row.addWidget(self.chk_top)
        row.addStretch(1)
        row.addWidget(btn_tray)
        row.addWidget(btn_mini)
        row.addWidget(btn_profile)
        row.addWidget(btn_settings)
        return row

    # ---- Actions ---------------------------------------------------------
    def on_search(self) -> None:
        """Route by the SHAPE of the input, not detect_kind() — a 12-digit
        string with a bad control digit must say so ("неверный ИИН"), not
        fall through to the generic "enter an ИИН or code" message, and
        likewise for a UUID-shaped-but-invalid document code."""
        value = self.search_input.text().strip()
        if value.isdigit() and len(value) == 12:
            self._search_iin(value)
        elif DEFAULT_DOC_CODE_RE.match(value):
            self._search_doc(value)
        else:
            self.search_status.setText("Статус: введите 12-значный ИИН или код документа.")
            self.search_error.emit("Введите 12-значный ИИН или код документа.")

    def _search_iin(self, iin: str) -> None:
        if not is_valid_iin(iin):
            self.search_status.setText("Статус: неверный ИИН (12 цифр, контрольный разряд).")
            self.search_error.emit("Неверный ИИН (12 цифр, контрольный разряд).")
            return
        self.search_status.setText("Статус: идёт поиск…")
        self.search_started.emit()
        self.btn_search.setEnabled(False)
        worker = SearchWorker("iin", iin, self.selectors,
                              self.cfg.parser_timeout_ms, self.cfg.headless)
        self._thread = run_in_thread(self, worker, self._on_iin_done, self._on_fail)

    def _on_iin_done(self, payload: dict) -> None:
        self.btn_search.setEnabled(True)
        branch = payload["branch"]
        if branch == BRANCH_NO_ARREST:
            self.search_status.setText("Статус: арестов не найдено.")
            body = self._template_body("tpl4")
            answer_text = self.templates.render(body, profile=self.profile,
                                                 signature_defaults=self.cfg.signature_defaults)
        else:
            self.search_status.setText("Статус: найдено исполнительное производство.")
            details = payload.get("details", [])
            primary = details[0] if details else {}
            ctx = {
                "[СПИСОК СИ]": self._format_si_list(details),
                "[ФИО СИ]": primary.get("si_fio", ""),
                "[Телефон из Excel]": primary.get("si_phone", ""),
                "[Адрес СИ]": primary.get("si_address", ""),
                "[Номер ИП]": primary.get("ip_number", ""),
            }
            body = self._template_body("tpl1")
            answer_text = self.templates.render(body, profile=self.profile, context=ctx,
                                                 signature_defaults=self.cfg.signature_defaults)
        self.search_answer.setPlainText(answer_text)
        self.history.add(HistoryEntry(self.search_input.text().strip(), "iin", branch, answer_text))
        self._refresh_history_panel()
        if self.cfg.get_bool("ui", "autocopy", False):
            self._copy(self.search_answer.toPlainText())
        self.search_done.emit()

    def _search_doc(self, code: str) -> None:
        if not is_valid_doc_code(code):
            self.search_status.setText("Статус: неверный код документа.")
            self.search_error.emit("Неверный код документа.")
            return
        self.search_status.setText("Статус: проверка…")
        self.search_started.emit()
        self.btn_search.setEnabled(False)
        worker = SearchWorker("doc_code", code, self.selectors,
                              self.cfg.parser_timeout_ms, self.cfg.headless)
        self._thread = run_in_thread(self, worker, self._on_doc_done, self._on_fail)

    def _on_doc_done(self, payload: dict) -> None:
        self.btn_search.setEnabled(True)
        branch = payload["branch"]
        tpl = "tpl2" if branch == BRANCH_DOC_VALID else "tpl3"
        self.search_status.setText("Статус: документ действителен." if branch == BRANCH_DOC_VALID
                                   else "Статус: документ не найден.")
        answer_text = self.templates.render(self._template_body(tpl), profile=self.profile,
                                            signature_defaults=self.cfg.signature_defaults)
        self.search_answer.setPlainText(answer_text)
        self.history.add(HistoryEntry(self.search_input.text().strip(), "doc_code", branch, answer_text))
        self._refresh_history_panel()
        self.search_done.emit()

    def _on_fail(self, kind: str, msg: str) -> None:
        # Shared callback for both the ИИН search and doc-check workers (see
        # _search_iin/_search_doc) — both now write to the single shared
        # search_status/btn_search after the tab merge, so `kind` no longer
        # selects a widget, it's just part of the worker.failed signal shape.
        self.btn_search.setEnabled(True)
        QMessageBox.warning(self, "Не удалось выполнить", msg)
        self.search_status.setText("Статус: ошибка. " + msg)
        self.search_error.emit(msg)

    # ---- Helpers ---------------------------------------------------------
    def _template_body(self, sub_id: str) -> str:
        for theme in self.templates.themes:
            for sub in theme.subtopics:
                if sub.id == sub_id:
                    return sub.body
        return "[шаблон не найден: " + sub_id + "]"

    def _copy(self, text: str) -> None:
        from PySide6.QtWidgets import QApplication
        self.clipboard_watcher.ignore_next()
        QApplication.clipboard().setText(text or "")

    def _apply_always_on_top(self, on: bool, *, show: bool = True) -> None:
        flags = self.windowFlags()
        if on:
            flags |= Qt.WindowStaysOnTopHint
        else:
            flags &= ~Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        if show:
            # Re-showing is required for a windowFlags change to take effect on an
            # already-visible window; skipped at construction time so a
            # start_minimized launch doesn't briefly flash the window.
            self.show()
        self.cfg.set("ui", "always_on_top", str(on).lower())
        self.cfg.save()

    def open_mini_mode(self) -> None:
        from ui.mini_mode import MiniWindow
        self._mini = MiniWindow(self)
        # MiniWindow is its own top-level widget, not a child MainWindow relies
        # on for stylesheet cascading — apply the theme explicitly (see
        # open_profile/open_settings for the same fix on dialogs).
        apply_theme(self._mini, self.cfg.theme, self.cfg.text_scale)
        self._mini.show()
        self.hide()

    def open_profile(self) -> None:
        from ui.profile_dialog import ProfileDialog
        dlg = ProfileDialog(self.profile, self.cfg.signature_defaults, self)
        # QDialog is a separate top-level window — it does not inherit the
        # stylesheet set on MainWindow, so apply it explicitly here.
        apply_theme(dlg, self.cfg.theme, self.cfg.text_scale)
        apply_titlebar_color(dlg, self.cfg.theme)
        if dlg.exec():
            self.profile = dlg.values()
            paths.profile_path().write_text(
                json.dumps(self.profile, ensure_ascii=False, indent=2), encoding="utf-8")

    def open_settings(self) -> None:
        from ui.settings_dialog import SettingsDialog
        dlg = SettingsDialog(self.cfg, self)
        apply_theme(dlg, self.cfg.theme, self.cfg.text_scale)
        apply_titlebar_color(dlg, self.cfg.theme)
        if dlg.exec():
            # Theme may have changed — re-apply to the still-visible main
            # window, including the titlebar (it doesn't update itself).
            apply_theme(self, self.cfg.theme, self.cfg.text_scale)
            apply_titlebar_color(self, self.cfg.theme)

    def _load_profile(self) -> dict:
        p = paths.profile_path()
        if p.exists():
            # Tolerates an old-shape file (fio+position+phone+email) fine —
            # only "fio" is ever read now; it gets rewritten to the new
            # fio-only shape the next time the operator saves their profile.
            return json.loads(p.read_text(encoding="utf-8"))
        return {"fio": ""}

    def cleanup_on_exit(self) -> None:
        """Privacy: drop in-memory history; clear browser cache dir if any."""
        self.history.clear()
        self.history_list.clear()
        self.hotkeys.clear()
        self.tray.hide()
