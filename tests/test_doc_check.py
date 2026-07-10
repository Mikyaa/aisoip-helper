"""
doc_check.check() exercised against a fake Playwright Page — no live site.
Covers the download-vs-marker race and the "neither happened" timeout path.
"""
import pytest

from app.constants import BRANCH_DOC_INVALID, BRANCH_DOC_VALID
from core.browser import doc_check


class FakeSelectors:
    def __init__(self, section: dict):
        self._section = section

    def section(self, name: str) -> dict:
        return self._section


class FakeLocator:
    def __init__(self, visible_after: int | None):
        self._visible_after = visible_after
        self._calls = 0

    def is_visible(self) -> bool:
        self._calls += 1
        return self._visible_after is not None and self._calls >= self._visible_after


class FakeDownload:
    def cancel(self) -> None:
        pass


class FakePage:
    def __init__(self, *, download_after: int | None = None, marker_visible_after: int | None = None):
        self._download_after = download_after
        self._download_handler = None
        self._ticks = 0
        self._marker_loc = FakeLocator(marker_visible_after)

    def goto(self, url, **kwargs): pass
    def fill(self, sel, value): pass
    def click(self, sel): pass
    def on(self, event, handler):
        if event == "download":
            self._download_handler = handler

    def get_by_text(self, text):
        return self._marker_loc

    def locator(self, sel):
        return self._marker_loc

    def wait_for_timeout(self, ms):
        self._ticks += 1
        if self._download_after is not None and self._ticks >= self._download_after:
            if self._download_handler:
                self._download_handler(FakeDownload())
                self._download_handler = None  # fire once


class FakeBrowserSession:
    def __init__(self, page: FakePage):
        self._page = page

    def __call__(self, timeout_ms, headless):
        return self

    def __enter__(self):
        self.page = self._page
        return self

    def __exit__(self, *exc):
        return False


def _patch_session(monkeypatch, page: FakePage):
    monkeypatch.setattr(doc_check, "BrowserSession", FakeBrowserSession(page))


def test_download_wins_when_invalid_marker_configured(monkeypatch):
    page = FakePage(download_after=1, marker_visible_after=None)
    _patch_session(monkeypatch, page)
    selectors = FakeSelectors({
        "url": "https://example.test/check", "input": "input", "submit": "button",
        "invalid_marker": "text=Документ не найден",
    })
    branch = doc_check.check("code", selectors, timeout_ms=1000, headless=True)
    assert branch == BRANCH_DOC_VALID


def test_marker_wins_when_no_download(monkeypatch):
    page = FakePage(download_after=None, marker_visible_after=1)
    _patch_session(monkeypatch, page)
    selectors = FakeSelectors({
        "url": "https://example.test/check", "input": "input", "submit": "button",
        "invalid_marker": "text=Документ не найден",
    })
    branch = doc_check.check("code", selectors, timeout_ms=1000, headless=True)
    assert branch == BRANCH_DOC_INVALID


def test_valid_marker_mode_returns_valid_when_marker_visible(monkeypatch):
    page = FakePage(download_after=None, marker_visible_after=1)
    _patch_session(monkeypatch, page)
    selectors = FakeSelectors({
        "url": "https://example.test/check", "input": "input", "submit": "button",
        "valid_marker": ".doc-valid",
    })
    branch = doc_check.check("code", selectors, timeout_ms=1000, headless=True)
    assert branch == BRANCH_DOC_VALID


def test_raises_when_neither_marker_nor_download_appear(monkeypatch):
    page = FakePage(download_after=None, marker_visible_after=None)
    _patch_session(monkeypatch, page)
    selectors = FakeSelectors({
        "url": "https://example.test/check", "input": "input", "submit": "button",
        "invalid_marker": "text=Документ не найден",
    })
    with pytest.raises(TimeoutError):
        doc_check.check("code", selectors, timeout_ms=500, headless=True)


def test_raises_not_implemented_when_selectors_missing(monkeypatch):
    page = FakePage()
    _patch_session(monkeypatch, page)
    selectors = FakeSelectors({"url": "", "input": "", "submit": ""})
    with pytest.raises(NotImplementedError):
        doc_check.check("code", selectors, timeout_ms=500, headless=True)
