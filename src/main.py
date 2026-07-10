"""
Entry point for AIS OIP Helper.

Boot order matters:
  1. point Playwright at the bundled Chromium (before any Playwright import),
  2. copy factory defaults into %APPDATA% on first run,
  3. build the QApplication + main window,
  4. on exit, drop in-memory history and clear the browser cache dir (privacy).
"""
from __future__ import annotations

import sys
from pathlib import Path

# Make `src/` importable both in dev and when frozen.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from core.browser.driver import configure_bundled_browser  # noqa: E402


def main() -> int:
    configure_bundled_browser()

    from app import paths
    paths.ensure_user_files()

    from app.logging_setup import setup_logging
    logger = setup_logging()
    logger.info("Приложение запущено")

    from PySide6.QtWidgets import QApplication
    from app.config import Config
    from ui.main_window import MainWindow

    cfg = Config()
    app = QApplication(sys.argv)
    app.setApplicationName("AISOIP-Helper")

    window = MainWindow(cfg)
    if not cfg.start_minimized:
        window.show()

    exit_code = app.exec()

    # Privacy cleanup: history is already in-memory only; also purge any cache.
    window.cleanup_on_exit()
    logger.info("Приложение завершает работу (код=%d)", exit_code)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
