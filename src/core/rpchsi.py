"""
РПЧСИ (Региональная палата частных судебных исполнителей) directory.

Source: https://zhso.kz/ru/kontakty  (loaded into rpchsi.json).
Business rule (from spec): if a chamber has NO call-center number,
use the "Ведущий специалист" phone instead.
"""
from __future__ import annotations

import json
from dataclasses import dataclass

from app import paths


@dataclass
class Chamber:
    region: str
    call_center: str = ""
    leading_specialist: str = ""

    @property
    def contact_phone(self) -> str:
        """Applies the spec rule."""
        return self.call_center.strip() or self.leading_specialist.strip()


class RpchsiDirectory:
    def __init__(self) -> None:
        self.chambers: list[Chamber] = []
        self.load()

    def load(self) -> None:
        p = paths.rpchsi_path()
        if not p.exists():
            return
        data = json.loads(p.read_text(encoding="utf-8"))
        self.chambers = [
            Chamber(
                region=c.get("region", ""),
                call_center=c.get("call_center", ""),
                leading_specialist=c.get("leading_specialist", ""),
            )
            for c in data
        ]

    def regions(self) -> list[str]:
        return [c.region for c in self.chambers]

    def find(self, region: str) -> Chamber | None:
        for c in self.chambers:
            if c.region == region:
                return c
        return None

    def phone_for(self, region: str) -> str:
        c = self.find(region)
        return c.contact_phone if c else ""
