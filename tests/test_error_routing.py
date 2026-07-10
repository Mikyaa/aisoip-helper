"""
Failure routing: SearchWorker must emit (kind, message) so a shared fail
handler can surface the error. Since the "Поиск"/"Проверка документа" tabs
were merged into one unified search tab (see main_window.on_search()), both
kinds now land on the SAME status label/button — this used to route to
iin_status vs doc_status. No real browser/site involved — search()/check()
are monkeypatched to raise directly.
"""
import pytest

from ui import main_window as main_window_module
from ui.worker import SearchWorker


def test_worker_emits_kind_with_message_on_iin_failure(monkeypatch):
    def _boom(*args, **kwargs):
        raise RuntimeError("simulated failure")
    monkeypatch.setattr("core.browser.arrest_search.search", _boom)

    worker = SearchWorker("iin", "900101300007", selectors=None, timeout_ms=1000, headless=True)
    captured = []
    worker.failed.connect(lambda kind, msg: captured.append((kind, msg)))
    worker.run()

    assert len(captured) == 1
    kind, msg = captured[0]
    assert kind == "iin"
    assert "simulated failure" in msg


def test_worker_emits_kind_with_message_on_doc_code_failure(monkeypatch):
    def _boom(*args, **kwargs):
        raise RuntimeError("simulated failure")
    monkeypatch.setattr("core.browser.doc_check.check", _boom)

    worker = SearchWorker("doc_code", "12345678-90ab-cdef-1234-567890abcdef",
                           selectors=None, timeout_ms=1000, headless=True)
    captured = []
    worker.failed.connect(lambda kind, msg: captured.append((kind, msg)))
    worker.run()

    assert len(captured) == 1
    kind, msg = captured[0]
    assert kind == "doc_code"
    assert "simulated failure" in msg


class _FakeLabel:
    def __init__(self):
        self.text = None
    def setText(self, text):
        self.text = text


class _FakeButton:
    def __init__(self):
        self.enabled = False
    def setEnabled(self, value):
        self.enabled = value


class _FakeSignal:
    """Stand-in for MainWindow.search_error (a real Signal) — just records
    what would have been emitted, for MiniWindow's status label to react to."""
    def __init__(self):
        self.emitted = []
    def emit(self, *args):
        self.emitted.append(args)


class _FakeMainWindow:
    """Bare stand-in with just the attributes _on_fail touches — avoids
    constructing a real QApplication/MainWindow just for this routing test."""
    def __init__(self):
        self.search_status = _FakeLabel()
        self.btn_search = _FakeButton()
        self.search_error = _FakeSignal()


@pytest.fixture(autouse=True)
def _no_modal_dialog(monkeypatch):
    # _on_fail shows a real QMessageBox.warning(...) — make it a no-op so this
    # test never blocks on a modal dialog regardless of environment/session.
    monkeypatch.setattr(main_window_module.QMessageBox, "warning", lambda *a, **k: None)


def test_on_fail_writes_error_to_shared_status_for_doc_code():
    fake = _FakeMainWindow()
    main_window_module.MainWindow._on_fail(fake, "doc_code", "код не прошёл проверку")

    assert fake.search_status.text == "Статус: ошибка. код не прошёл проверку"
    assert fake.btn_search.enabled is True
    assert fake.search_error.emitted == [("код не прошёл проверку",)]


def test_on_fail_writes_error_to_shared_status_for_iin():
    fake = _FakeMainWindow()
    main_window_module.MainWindow._on_fail(fake, "iin", "браузер не запустился")

    assert fake.search_status.text == "Статус: ошибка. браузер не запустился"
    assert fake.btn_search.enabled is True
    assert fake.search_error.emitted == [("браузер не запустился",)]
