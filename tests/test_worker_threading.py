"""
Cross-thread signal delivery: SearchWorker.run() executes on a plain
threading.Thread (see ui/worker.py docstring — QThread hangs Playwright's
sync API). This proves Qt's default AutoConnection still does its job in that
setup: because `finished`/`failed` are Qt Signals on a QObject that keeps its
thread affinity on the main/Qt thread (SearchWorker is never moveToThread()'d),
emitting them from a *different* thread (a plain OS thread, not even a
QThread) makes Qt queue the slot call onto the receiver's thread instead of
invoking it directly on the worker's background thread. So any widget
touches inside _on_iin_done/_on_doc_done/_on_fail (see ui/main_window.py) are
safe even though the emit happens off the Qt thread.

No real browser/site involved — arrest_search.search()/doc_check.check() are
monkeypatched to return instantly.
"""
import threading

from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer

from ui.worker import SearchWorker, run_in_thread


def _app() -> QCoreApplication:
    app = QCoreApplication.instance()
    return app if app is not None else QCoreApplication([])


def test_finished_is_delivered_on_main_thread_not_the_worker_thread(monkeypatch):
    _app()
    main_thread_id = threading.get_ident()
    worker_thread_id = {}

    def _fake_search(*args, **kwargs):
        from app.constants import BRANCH_NO_ARREST
        from core.browser.arrest_search import ArrestResult
        worker_thread_id["id"] = threading.get_ident()
        return ArrestResult(BRANCH_NO_ARREST)

    monkeypatch.setattr("core.browser.arrest_search.search", _fake_search)

    worker = SearchWorker("iin", "900101300007", selectors=None, timeout_ms=1000, headless=True)
    received = {}
    loop = QEventLoop()

    def on_done(payload):
        received["thread_id"] = threading.get_ident()
        received["payload"] = payload
        loop.quit()

    def on_fail(kind, msg):
        received["error"] = (kind, msg)
        loop.quit()

    thread = run_in_thread(None, worker, on_done, on_fail)
    QTimer.singleShot(5000, loop.quit)  # safety timeout only — must not be what ends the test
    loop.exec()
    thread.join(timeout=1)

    assert "error" not in received
    assert worker_thread_id["id"] != main_thread_id  # run() really executed off-thread
    assert received.get("thread_id") == main_thread_id  # but the slot ran on the Qt thread
    assert received["payload"]["branch"] == "no_arrest"


def test_failed_is_delivered_on_main_thread_not_the_worker_thread(monkeypatch):
    _app()
    main_thread_id = threading.get_ident()
    worker_thread_id = {}

    def _boom(*args, **kwargs):
        worker_thread_id["id"] = threading.get_ident()
        raise RuntimeError("simulated failure")

    monkeypatch.setattr("core.browser.arrest_search.search", _boom)

    worker = SearchWorker("iin", "900101300007", selectors=None, timeout_ms=1000, headless=True)
    received = {}
    loop = QEventLoop()

    def on_done(payload):
        received["payload"] = payload
        loop.quit()

    def on_fail(kind, msg):
        received["thread_id"] = threading.get_ident()
        received["error"] = (kind, msg)
        loop.quit()

    thread = run_in_thread(None, worker, on_done, on_fail)
    QTimer.singleShot(5000, loop.quit)
    loop.exec()
    thread.join(timeout=1)

    assert "payload" not in received
    assert worker_thread_id["id"] != main_thread_id
    assert received.get("thread_id") == main_thread_id
    assert received["error"][0] == "iin"
    assert "simulated failure" in received["error"][1]
