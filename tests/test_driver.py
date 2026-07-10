"""
BrowserSession.__enter__() exercised against a fake sync_playwright() — no
real browser, no driver subprocess, no live site. Covers the bug reproduced
live: a missing/broken Chromium install must fail fast and clearly instead of
hanging the search forever.
"""
import pytest

from core.browser.driver import (
    BrowserLaunchError, BrowserSession, ensure_russian_language, _LAUNCH_TIMEOUT_MS,
)


class _FakeChromium:
    def __init__(self, executable_path: str, launch_result=None, launch_error: Exception | None = None):
        self.executable_path = executable_path
        self._launch_result = launch_result
        self._launch_error = launch_error
        self.launch_calls: list[dict] = []

    def launch(self, **kwargs):
        self.launch_calls.append(kwargs)
        if self._launch_error is not None:
            raise self._launch_error
        return self._launch_result


class _FakePlaywright:
    def __init__(self, chromium: _FakeChromium):
        self.chromium = chromium
        self.stopped = False

    def stop(self):
        self.stopped = True


class _FakeSyncPlaywrightCM:
    """Mimics what sync_playwright() returns: an object with .start()."""
    def __init__(self, pw: _FakePlaywright):
        self._pw = pw

    def start(self):
        return self._pw


def _patch_sync_playwright(monkeypatch, pw: _FakePlaywright):
    import playwright.sync_api as pw_api
    monkeypatch.setattr(pw_api, "sync_playwright", lambda: _FakeSyncPlaywrightCM(pw))


def test_missing_chromium_executable_raises_fast_without_calling_launch(monkeypatch, tmp_path):
    missing_path = tmp_path / "does-not-exist" / "chrome.exe"
    chromium = _FakeChromium(str(missing_path))
    fake_pw = _FakePlaywright(chromium)
    _patch_sync_playwright(monkeypatch, fake_pw)

    with pytest.raises(BrowserLaunchError, match="Chromium"):
        with BrowserSession(timeout_ms=1000, headless=True):
            pass

    assert chromium.launch_calls == []  # never even attempted a (potentially slow) launch
    assert fake_pw.stopped is True       # driver process cleaned up, not leaked


def test_launch_failure_is_wrapped_in_browser_launch_error(monkeypatch, tmp_path):
    existing = tmp_path / "chrome.exe"
    existing.write_bytes(b"")
    chromium = _FakeChromium(str(existing), launch_error=RuntimeError("boom (simulated AV/driver failure)"))
    fake_pw = _FakePlaywright(chromium)
    _patch_sync_playwright(monkeypatch, fake_pw)

    with pytest.raises(BrowserLaunchError, match="Chromium"):
        with BrowserSession(timeout_ms=1000, headless=True):
            pass

    assert fake_pw.stopped is True


def test_successful_launch_passes_explicit_timeout_and_yields_page(monkeypatch, tmp_path):
    existing = tmp_path / "chrome.exe"
    existing.write_bytes(b"")

    class _FakeContext:
        def __init__(self):
            self.default_timeout = None
        def set_default_timeout(self, ms):
            self.default_timeout = ms
        def new_page(self):
            return "fake-page"

    class _FakeBrowser:
        def __init__(self):
            self.context = _FakeContext()
            self.closed = False
            self.new_context_calls: list[dict] = []
        def new_context(self, **kwargs):
            self.new_context_calls.append(kwargs)
            return self.context
        def close(self):
            self.closed = True

    browser = _FakeBrowser()
    chromium = _FakeChromium(str(existing), launch_result=browser)
    fake_pw = _FakePlaywright(chromium)
    _patch_sync_playwright(monkeypatch, fake_pw)

    with BrowserSession(timeout_ms=5000, headless=True) as bs:
        assert bs.page == "fake-page"

    assert chromium.launch_calls == [{"headless": True, "timeout": _LAUNCH_TIMEOUT_MS}]
    assert browser.new_context_calls == [{"locale": "ru-RU"}]
    assert browser.context.default_timeout == 5000
    assert browser.closed is True
    assert fake_pw.stopped is True


class _FakeClickable:
    def __init__(self, raise_on_click: Exception | None = None):
        self.raise_on_click = raise_on_click
        self.clicked = False

    def click(self):
        self.clicked = True
        if self.raise_on_click:
            raise self.raise_on_click


class _FakePageForLanguage:
    """aisoip.adilet.gov.kz defaults to Kazakh; ensure_russian_language()
    clicks the globe-icon button then the "Русский язык" menu item."""
    def __init__(self, *, switcher_button: _FakeClickable, russian_option: _FakeClickable):
        self._switcher_button = switcher_button
        self._russian_option = russian_option
        self.locator_calls: list[str] = []
        self.text_calls: list[str] = []

    def locator(self, selector: str):
        self.locator_calls.append(selector)
        return self._switcher_button

    def get_by_text(self, text: str):
        self.text_calls.append(text)
        return self._russian_option


def test_ensure_russian_language_clicks_switcher_then_russian_option():
    switcher = _FakeClickable()
    russian = _FakeClickable()
    page = _FakePageForLanguage(switcher_button=switcher, russian_option=russian)

    ensure_russian_language(page)

    assert page.locator_calls == ["button:has(i.mdi-web)"]
    assert page.text_calls == ["Русский язык"]
    assert switcher.clicked is True
    assert russian.clicked is True


def test_ensure_russian_language_swallows_errors_without_raising():
    switcher = _FakeClickable(raise_on_click=RuntimeError("markup changed"))
    russian = _FakeClickable()
    page = _FakePageForLanguage(switcher_button=switcher, russian_option=russian)

    ensure_russian_language(page)  # must not raise — best-effort, logs a warning instead
