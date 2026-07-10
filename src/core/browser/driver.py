"""
Thin wrapper around Playwright's sync API.

IMPORTANT (packaging): before importing/launching Playwright we point it at the
Chromium that ships INSIDE the app, so the .exe never depends on a global
`playwright install`. Set the env var as early as possible.

Run browser work on a plain background thread (see ui/worker.py — NOT
QThread, Playwright's sync API hangs there) so the UI never freezes.
"""
from __future__ import annotations

import logging
import os
import sys
import time
from contextlib import contextmanager
from pathlib import Path

from app import paths

logger = logging.getLogger("aisoip.driver")

# Bounds ONLY the browser boot sequence (driver handshake done by .start() is
# not itself covered — see note in __enter__ below), independent of
# `timeout_ms` (which only bounds page actions via context.set_default_timeout).
# Booting a working Chromium install normally takes a couple of seconds; this
# is a generous cap so a broken/missing install fails in a bounded, reportable
# time instead of hanging the search forever.
_LAUNCH_TIMEOUT_MS = 15_000


# TEMPORARY diagnostic instrumentation — remove once the latency investigation
# it was added for is done. Logs how long a named stage (launch/goto/язык/
# ожидание таблицы/скачивание Excel) took into app.log, tagged "[TIMING]" so
# the lines are easy to grep out later. Timing itself runs even if the stage
# raises, so a slow *failure* still shows up (finally, not a plain return).
@contextmanager
def log_stage_duration(stage: str):
    start = time.perf_counter()
    try:
        yield
    finally:
        logger.info("[TIMING] %s: %.0f мс", stage, (time.perf_counter() - start) * 1000)


class BrowserLaunchError(RuntimeError):
    """Chromium couldn't be found or failed to start — raised instead of
    letting a missing/broken install hang or surface a cryptic Playwright
    stack trace. Caught by SearchWorker.run() (see ui/worker.py) same as any
    other exception, so it reaches the UI as a normal "failed" result."""


def configure_bundled_browser() -> None:
    """Call once at startup, before any Playwright import happens."""
    # PyInstaller windowed builds (console=False, see aisoip.spec) have no
    # console attached, so sys.stdin/stdout/stderr are None. Playwright's sync
    # API spawns a Node driver subprocess and its handshake can hang forever
    # (not raise) if those are None — confirmed live: the same search that
    # completes in ~8s from a normal console process never even reached
    # arrest_search's own first log line inside the packaged windowed exe.
    # Standard PyInstaller workaround: give it harmless real file objects.
    if sys.stdin is None:
        sys.stdin = open(os.devnull, "r")
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")

    browsers = paths.playwright_browsers_dir()
    if browsers.exists():
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(browsers)


def ensure_russian_language(page) -> None:
    """aisoip.adilet.gov.kz remembers its UI language client-side (vue-i18n,
    not server-side Accept-Language) and defaults to KAZAKH in a fresh
    session — confirmed live: status "Да" renders as "Иә", which
    selectors.yaml's status_yes_text ("Да") doesn't match, so a real arrest
    silently reads as "no arrest". Call once right after page.goto(url), in
    both arrest_search.search() and doc_check.check(), before touching any
    Russian-language selector.

    Best-effort: if the language switcher's markup ever changes, we log and
    move on rather than hard-failing the whole search over page furniture —
    but note that this exact silent-failure shape is what caused the bug
    above, so a WARNING here should not be ignored if it ever appears."""
    with log_stage_duration("язык"):
        try:
            page.locator("button:has(i.mdi-web)").click()
            page.get_by_text("Русский язык").click()
        except Exception as e:
            logger.warning("Не удалось переключить язык сайта на русский: %s", e)


class BrowserSession:
    """Context manager owning a Playwright page. Lazy-imports Playwright."""

    def __init__(self, timeout_ms: int = 30000, headless: bool = True) -> None:
        self.timeout_ms = timeout_ms
        self.headless = headless
        self._pw = None
        self._browser = None
        self.page = None

    def __enter__(self):
        configure_bundled_browser()
        from playwright.sync_api import sync_playwright  # local import on purpose

        # NOTE: sync_playwright().start() itself has no timeout in Playwright's
        # public API (it just starts the bundled driver process — ships with
        # the `playwright` package, no download needed, so it's not expected
        # to hang in practice). The failure mode we've actually hit is a
        # MISSING Chromium executable (playwright install chromium never run),
        # which is handled below without ever calling the slow/blocking launch.
        with log_stage_duration("launch"):
            self._pw = sync_playwright().start()
            try:
                executable_path = Path(self._pw.chromium.executable_path)
                if not executable_path.exists():
                    raise BrowserLaunchError(
                        f"Браузер Chromium не найден ({executable_path}). "
                        "Переустановите приложение или выполните: "
                        "python -m playwright install chromium")
                self._browser = self._pw.chromium.launch(
                    headless=self.headless, timeout=_LAUNCH_TIMEOUT_MS)
            except BrowserLaunchError:
                self._pw.stop()
                self._pw = None
                raise
            except Exception as e:
                self._pw.stop()
                self._pw = None
                raise BrowserLaunchError(
                    "Браузер Chromium не запускается. "
                    "Переустановите приложение или выполните: "
                    "python -m playwright install chromium") from e

        # locale="ru-RU" only sets Accept-Language/navigator.language — a
        # nice-to-have, but NOT what actually controls the site's language
        # (see ensure_russian_language() below for the real fix).
        context = self._browser.new_context(locale="ru-RU")
        context.set_default_timeout(self.timeout_ms)
        self.page = context.new_page()
        return self

    def __exit__(self, *exc):
        try:
            if self._browser:
                self._browser.close()
        finally:
            if self._pw:
                self._pw.stop()
