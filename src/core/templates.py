"""
Template store + placeholder engine.

Structure (templates.json):
{
  "signature_format": "{position} {fio}\\nтел.: {phone}\\ne-mail: {email}",
  "themes": [
    {"id": "...", "title": "Тема",
     "subtopics": [{"id": "...", "title": "Подтема", "body": "текст с [ФИО СИ] {signature}",
                    "children": [ ... ]}]}
  ]
}

Placeholders supported in a body:
  {signature}          -> fio from the operator profile + position/phone/email
                          from config.ini [signature] (org-wide standard, not
                          editable in the profile — see render())
  [СПИСОК СИ]          -> one block per unique (ФИО, телефон) across all
                          «Да»-rows' Excel results; a single СИ renders as a
                          plain two-line block, several as a numbered list
  [ФИО СИ]             -> primary (first) СИ's ФИО — kept for custom templates
  [Телефон из Excel]   -> primary (first) СИ's телефон — kept for custom templates
  [Телефон Call-центра РПЧСИ] -> filled from the РПЧСИ directory
Any placeholder left unresolved stays verbatim so the operator can spot it.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from app import paths


@dataclass
class Subtopic:
    id: str
    title: str
    body: str = ""
    children: list["Subtopic"] = field(default_factory=list)


@dataclass
class Theme:
    id: str
    title: str
    subtopics: list[Subtopic] = field(default_factory=list)


class TemplateStore:
    def __init__(self) -> None:
        self.signature_format = "{position} {fio}\nтел.: {phone}\ne-mail: {email}"
        self.themes: list[Theme] = []
        self.load()

    # persistence ----------------------------------------------------------
    def load(self) -> None:
        p = paths.templates_path()
        if not p.exists():
            return
        data = json.loads(p.read_text(encoding="utf-8"))
        self.signature_format = data.get("signature_format", self.signature_format)
        self.themes = [self._theme_from_dict(t) for t in data.get("themes", [])]

    def save(self) -> None:
        payload = {
            "signature_format": self.signature_format,
            "themes": [self._theme_to_dict(t) for t in self.themes],
        }
        paths.templates_path().write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    # import / export (design's "Менеджер Импорта/Экспорта") ---------------
    def export_to(self, path: str) -> None:
        payload = {
            "signature_format": self.signature_format,
            "themes": [self._theme_to_dict(t) for t in self.themes],
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)

    def import_from(self, path: str, merge: bool = False) -> None:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        imported = [self._theme_from_dict(t) for t in data.get("themes", [])]
        self.themes = self.themes + imported if merge else imported
        if not merge and "signature_format" in data:
            self.signature_format = data["signature_format"]
        self.save()

    # rendering ------------------------------------------------------------
    def render(self, body: str, *, profile: dict | None = None,
               signature_defaults: dict | None = None, context: dict | None = None) -> str:
        """Fill {signature} and any [Метка] placeholders present in `context`.
        {signature} = fio from `profile` (the only thing an operator edits,
        see ProfileDialog) + position/phone/email from `signature_defaults`
        (org-wide standard, sourced from config.ini [signature] by the
        caller — not from the profile)."""
        text = body
        if profile:
            defaults = signature_defaults or {}
            signature = self.signature_format.format(
                fio=profile.get("fio", ""),
                position=defaults.get("position", ""),
                phone=defaults.get("phone", ""),
                email=defaults.get("email", ""),
            )
            text = text.replace("{signature}", signature)
        for key, value in (context or {}).items():
            text = text.replace(key, str(value))
        return text

    # (de)serialization helpers -------------------------------------------
    def _theme_from_dict(self, d: dict) -> Theme:
        return Theme(
            id=d["id"], title=d["title"],
            subtopics=[self._sub_from_dict(s) for s in d.get("subtopics", [])],
        )

    def _sub_from_dict(self, d: dict) -> Subtopic:
        return Subtopic(
            id=d["id"], title=d["title"], body=d.get("body", ""),
            children=[self._sub_from_dict(c) for c in d.get("children", [])],
        )

    def _theme_to_dict(self, t: Theme) -> dict:
        return {"id": t.id, "title": t.title,
                "subtopics": [self._sub_to_dict(s) for s in t.subtopics]}

    def _sub_to_dict(self, s: Subtopic) -> dict:
        return {"id": s.id, "title": s.title, "body": s.body,
                "children": [self._sub_to_dict(c) for c in s.children]}
