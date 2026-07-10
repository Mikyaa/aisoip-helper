"""
Проверка электронного документа по коду на /documents/check-document.
Result -> Шаблон №2 (найден/действителен) или Шаблон №3 (не найден).

CONFIRMED (Phase 0): unlike a typical "result banner" page, a valid code makes
the site immediately start a PDF download (no separate «Скачать» button, no
on-page "valid" marker) — so success is detected via `page.expect_download()`,
same mechanism already used for the «Детали» button in arrest_search.py.
An invalid code instead shows a Vuetify snackbar with the text
"Документ не найден" (no download happens). Both outcomes race against the
same `timeout_ms`; if NEITHER happens in time, we raise rather than default to
either branch (a silent "valid" default would be actively wrong here).
"""
from __future__ import annotations

import logging

from app.constants import BRANCH_DOC_INVALID, BRANCH_DOC_VALID
from core.browser.arrest_search import _click_submit
from core.browser.driver import BrowserSession, ensure_russian_language, log_stage_duration
from core.selectors import Selectors

logger = logging.getLogger("aisoip.doc_check")

_POLL_INTERVAL_MS = 250


def _marker_locator(page, marker: str):
    """`marker` is either a CSS selector, or, prefixed with "text=", matched by
    visible text (used here for the "Документ не найден" snackbar, which has
    no stable CSS class of its own — same "text=" convention as _click_submit,
    just resolved as a generic locator instead of a button click)."""
    if marker.startswith("text="):
        return page.get_by_text(marker[len("text="):])
    return page.locator(marker)


def check(code: str, selectors: Selectors, timeout_ms: int, headless: bool) -> str:
    sec = selectors.section("doc_check")
    url = sec.get("url", "")
    input_sel = sec.get("input", "form.v-form input[type='text']")
    submit_sel = sec.get("submit", "form.v-form button[type='submit']")
    valid_marker = sec.get("valid_marker", "")
    invalid_marker = sec.get("invalid_marker", "")

    if not (url and input_sel and submit_sel and (valid_marker or invalid_marker)):
        logger.error("Проверка документа: селекторы не настроены (doc_check)")
        raise NotImplementedError("doc_check: selectors not confirmed — Phase 0")

    # Whichever marker the operator configured is authoritative; the other
    # outcome is inferred (see module docstring — only one of the two is
    # normally set).
    if invalid_marker:
        marker, branch_if_marker_visible, branch_if_download = (
            invalid_marker, BRANCH_DOC_INVALID, BRANCH_DOC_VALID)
    else:
        marker, branch_if_marker_visible, branch_if_download = (
            valid_marker, BRANCH_DOC_VALID, BRANCH_DOC_INVALID)

    with BrowserSession(timeout_ms=timeout_ms, headless=headless) as bs:
        page = bs.page
        with log_stage_duration("goto"):
            # See arrest_search.py — domcontentloaded is enough, the code below
            # already waits for its own marker (download or the invalid-code
            # snackbar) rather than relying on goto() to settle everything.
            page.goto(url, wait_until="domcontentloaded")
        ensure_russian_language(page)  # times itself ("язык")
        page.fill(input_sel, code)

        downloads: list = []
        page.on("download", lambda d: downloads.append(d))

        _click_submit(page, submit_sel)

        marker_loc = _marker_locator(page, marker)
        deadline_ms = timeout_ms
        elapsed_ms = 0
        while elapsed_ms < deadline_ms:
            if downloads:
                try:
                    downloads[0].cancel()
                except Exception:
                    pass  # best-effort: we only need the event, not the file
                logger.info("Проверка документа завершена: результат=%s", branch_if_download)
                return branch_if_download
            if marker_loc.is_visible():
                logger.info("Проверка документа завершена: результат=%s", branch_if_marker_visible)
                return branch_if_marker_visible
            page.wait_for_timeout(_POLL_INTERVAL_MS)
            elapsed_ms += _POLL_INTERVAL_MS

        logger.error("Проверка документа: не дождались ни скачивания, ни маркера результата за timeout_ms=%d", timeout_ms)
        raise TimeoutError(
            "Проверка документа: сайт не ответил за отведённое время "
            "(ни скачивание, ни результат проверки не появились)")
