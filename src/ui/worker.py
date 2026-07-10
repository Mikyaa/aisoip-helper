"""
Background worker so Playwright never blocks the UI thread.

Emits `finished(dict)` with a plain-dict payload (thread-safe to hand to UI).
Keep browser objects OUT of signals — only serialisable results cross threads.

CONFIRMED LIVE (do not "simplify" this back to QThread): Playwright's sync
API hangs indefinitely — no exception, no timeout, forever — when its whole
call chain (sync_playwright().start() + browser launch + page actions) runs
inside a QThread (whether via moveToThread or a QThread subclass), even with
a real, working Chromium install. The exact same code, run on a plain Python
threading.Thread, completes normally. So SearchWorker.run() is executed on a
stdlib thread, not a QThread — Qt's signal/slot auto-connection still safely
marshals `finished`/`failed` to the GUI thread because `worker` keeps its
thread affinity there (it's never moveToThread()'d anywhere).
"""
from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Signal

from core.selectors import Selectors


class SearchWorker(QObject):
    finished = Signal(dict)
    failed = Signal(str, str)  # (kind, message) — lets a shared fail-handler
                                # route the message to the right tab's status

    def __init__(self, kind: str, value: str, selectors: Selectors,
                 timeout_ms: int, headless: bool) -> None:
        super().__init__()
        self.kind = kind            # 'iin' | 'doc_code'
        self.value = value
        self.selectors = selectors
        self.timeout_ms = timeout_ms
        self.headless = headless

    def run(self) -> None:
        try:
            if self.kind == "iin":
                from core.browser.arrest_search import search
                r = search(self.value, self.selectors, self.timeout_ms, self.headless)
                if r.error:
                    self.failed.emit(self.kind, r.error)
                    return
                payload = {
                    "kind": "iin",
                    "branch": r.branch,
                    "details": [d.__dict__ for d in r.details],
                    "obremeneniya": r.obremeneniya_yes,
                }
                self.finished.emit(payload)
            else:
                from core.browser.doc_check import check
                branch = check(self.value, self.selectors, self.timeout_ms, self.headless)
                self.finished.emit({"kind": "doc_code", "branch": branch})
        except NotImplementedError as e:
            self.failed.emit(self.kind, f"Функция ещё не настроена (Phase 0): {e}")
        except Exception as e:  # noqa: BLE001 - surface anything to the UI
            # Also the path for BrowserLaunchError (core/browser/driver.py) —
            # a missing/broken Chromium install now raises fast instead of
            # hanging, so it lands here like any other failure and always
            # results in `failed` being emitted (never neither signal).
            self.failed.emit(self.kind, f"Ошибка парсера: {e}")


def run_in_thread(parent, worker: SearchWorker, on_done, on_fail):
    """Run worker.run() on a plain thread (see module docstring for why not
    QThread) and wire its signals to the given callbacks. `parent` is kept
    for call-site compatibility (main_window passes `self`) but unused here —
    a stdlib thread has no Qt parent-child ownership."""
    worker.finished.connect(on_done)
    worker.failed.connect(on_fail)
    thread = threading.Thread(target=worker.run, daemon=True)
    thread.start()
    return thread
