"""
Session history — IN-MEMORY ONLY.

Privacy policy: ИИН / document codes / СИ contacts are personal data and are
NEVER persisted to disk. This deque lives only while the app is running and
is dropped on exit (see main.py cleanup). Cap matches the design (~10).
"""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field

from app.constants import SESSION_HISTORY_LIMIT


@dataclass
class HistoryEntry:
    query: str          # the ИИН or code (masked when displayed)
    kind: str           # 'iin' | 'doc_code'
    result_branch: str  # e.g. no_arrest / has_arrest / doc_valid / doc_invalid
    answer: str = ""    # the rendered template text, so history can re-copy it
    ts: float = field(default_factory=time.time)

    def masked(self) -> str:
        if len(self.query) <= 4:
            return self.query
        return self.query[:4] + "•" * (len(self.query) - 6) + self.query[-2:]


class SessionHistory:
    def __init__(self) -> None:
        self._items: deque[HistoryEntry] = deque(maxlen=SESSION_HISTORY_LIMIT)

    def add(self, entry: HistoryEntry) -> None:
        self._items.appendleft(entry)

    def items(self) -> list[HistoryEntry]:
        return list(self._items)

    def clear(self) -> None:
        self._items.clear()
