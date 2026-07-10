"""
Rotating file logging in %APPDATA%\\AISOIP-Helper\\logs\\.

Privacy rule: never log an ИИН/БИН (12 digits) or a document code (36-char
UUID, confirmed Phase 0 — e.g. "8fb1dfc7-a003-4287-9961-9b13ea76e854").
`_PiiFilter` is a safety net that scrubs both patterns from every record's
rendered message before it reaches the handler, in case a caller passes one
in by mistake — callers should still avoid logging ИИН/code/СИ contacts
(phone, ФИО) directly.
"""
from __future__ import annotations

import logging
import re
from logging.handlers import RotatingFileHandler

from app import paths

LOGGER_NAME = "aisoip"

_IIN_RE = re.compile(r"\b\d{12}\b")
_DOC_CODE_RE = re.compile(
    r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")


class _PiiFilter(logging.Filter):
    """Redacts 12-digit (ИИН/БИН) and UUID (document code) sequences."""

    def filter(self, record: logging.LogRecord) -> bool:
        message = _IIN_RE.sub("[ИИН СКРЫТ]", record.getMessage())
        message = _DOC_CODE_RE.sub("[КОД СКРЫТ]", message)
        record.msg = message
        record.args = ()
        return True


def setup_logging(level: int = logging.INFO) -> logging.Logger:
    """Configure the app logger with a rotating file handler. Safe to call more than once."""
    logger = logging.getLogger(LOGGER_NAME)
    if logger.handlers:
        return logger

    logger.setLevel(level)
    logger.propagate = False

    handler = RotatingFileHandler(
        paths.logs_dir() / "app.log", maxBytes=1_000_000, backupCount=5, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    handler.addFilter(_PiiFilter())
    logger.addHandler(handler)
    return logger
