"""
Input validators.

ИИН/БИН — 12 digits with a real control-digit check (used by the smart
clipboard to auto-detect a copied ИИН). Document code — confirmed (Phase 0)
to be a 36-char UUID (8-4-4-4-12 hex, dashed, e.g.
"8fb1dfc7-a003-4287-9961-9b13ea76e854"), not the originally assumed 32
alphanumeric chars — configurable via a regex if the site's format changes again.
"""
from __future__ import annotations

import re

_W1 = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]
_W2 = [3, 4, 5, 6, 7, 8, 9, 10, 11, 1, 2]

# Standard UUID shape: 8-4-4-4-12 hex digits, dashed. Override in config if needed.
DEFAULT_DOC_CODE_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
IIN_RE = re.compile(r"\b\d{12}\b")


def is_valid_iin(value: str) -> bool:
    """True if `value` is a 12-digit ИИН/БИН with a valid control digit."""
    if not value or len(value) != 12 or not value.isdigit():
        return False
    d = [int(c) for c in value]
    control = sum(d[i] * _W1[i] for i in range(11)) % 11
    if control == 10:
        control = sum(d[i] * _W2[i] for i in range(11)) % 11
        if control == 10:
            return False
    return control == d[11]


def is_valid_doc_code(value: str, pattern: re.Pattern | None = None) -> bool:
    pattern = pattern or DEFAULT_DOC_CODE_RE
    return bool(value) and bool(pattern.match(value.strip()))


def detect_kind(text: str) -> str | None:
    """
    Classify a clipboard string. Returns 'iin', 'doc_code', or None.
    Only fires on a confident match so the smart clipboard isn't noisy.
    """
    if not text:
        return None
    t = text.strip()
    if is_valid_iin(t):
        return "iin"
    if is_valid_doc_code(t):
        return "doc_code"
    # also catch an ИИН embedded in a longer paste
    m = IIN_RE.search(t)
    if m and is_valid_iin(m.group(0)):
        return "iin"
    return None
