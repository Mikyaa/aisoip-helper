"""
One-off scraper: РПЧСИ (региональные палаты частных судебных исполнителей)
contacts from https://zhso.kz/ru/kontakty -> src/resources/rpchsi.default.json.

Run manually, and re-run whenever contacts change on the site:

    python scripts/scrape_rpchsi.py

The site's markup is a set of Bootstrap modals, one per region. A short link
(`city_item_head`) opens the matching modal (`#cityModalN`) that holds the
full card. Formatting inside each card is inconsistent between regions (see
CALL_CENTER_RE below), so every bit of parsing logic that depends on the
page's shape lives in the CONSTANTS block below — adjust here first if the
site's markup changes and this script starts failing.

This script never invents data: if a selector below doesn't match anything
on the live page, it raises with a message naming exactly what wasn't found,
instead of writing an empty/partial rpchsi.default.json.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import requests
from bs4 import BeautifulSoup

# --- CONSTANTS: adjust here first if zhso.kz changes its markup ------------
SOURCE_URL = "https://zhso.kz/ru/kontakty"
REQUEST_TIMEOUT_S = 20
USER_AGENT = "Mozilla/5.0 (compatible; AISOIP-Helper-Scraper/1.0)"

# Each region is a `<a href="#cityModalN">` inside a "city_item" block; its
# short display name (e.g. "Астана") is the link's <span> text. This becomes
# the "region" key used by RpchsiDirectory.find()/phone_for().
CITY_LINK_SELECTOR = "div.city_item a.city_item_head"

# The full chamber card is a SIBLING modal, matched by id (from the href
# above). Its free-text title line carries the address + phone numbers, and
# (only on some regions) a "Call-центр: <phone>" marker mixed into the rest.
MODAL_TITLE_SELECTOR = "div.title.mb30"

# Real-world data quality: at least one region on the live site spells "call"
# with Cyrillic homoglyphs (с/а instead of Latin c/a) — [cс][aа] tolerates both
# without a separate normalization pass.
CALL_CENTER_RE = re.compile(
    r"[cс][aа]ll[\s\-]*центр\s*[:\-]?\s*(?:тел\.?:?\s*)?([+\d][\d\s\-()]{5,}\d)",
    re.IGNORECASE,
)

# Each staff member inside a card is a "contact_item": ФИО in `.team_title`,
# position in `.team_text`, phone in `.team_phone` (an <a href="tel:...">).
CONTACT_ITEM_SELECTOR = "div.contact_item"
ROLE_SELECTOR = "div.team_text"
PHONE_SELECTOR = "a.team_phone"

# Business rule (per spec, already implemented in Chamber.contact_phone):
# "ведущий специалист" is the fallback contact when there's no call-center.
# Matched case-insensitively; some chambers list more than one (a general one
# plus a "по вопросам алиментов" variant) — first one IN PAGE ORDER *that also
# has a phone link* wins (some entries on the live site have a matching role
# but no <a class="team_phone"> — a data gap on zhso.kz, not something to
# invent a number for; we just skip to the next candidate).
LEADING_SPECIALIST_RE = re.compile(r"ведущий\s+специалист", re.IGNORECASE)

OUTPUT_PATH = Path(__file__).resolve().parents[1] / "src" / "resources" / "rpchsi.default.json"
# ----------------------------------------------------------------------------


def _clean_phone(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def fetch_html(url: str = SOURCE_URL) -> str:
    resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=REQUEST_TIMEOUT_S)
    resp.raise_for_status()
    return resp.text


def parse_chambers(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    links = soup.select(CITY_LINK_SELECTOR)
    if not links:
        raise RuntimeError(
            f"Не найдено ни одной ссылки на палату по селектору '{CITY_LINK_SELECTOR}' "
            "— вёрстка сайта могла измениться, проверьте константы в начале файла.")

    chambers: list[dict] = []
    for link in links:
        modal_id = link.get("href", "").lstrip("#")
        span = link.find("span")
        region = span.get_text(strip=True) if span else ""
        if not modal_id or not region:
            raise RuntimeError(f"Не удалось определить регион/id модального окна для ссылки: {link}")

        modal = soup.find(id=modal_id)
        if modal is None:
            raise RuntimeError(f"Не найдено модальное окно #{modal_id} для региона «{region}».")

        title_el = modal.select_one(MODAL_TITLE_SELECTOR)
        if title_el is None:
            raise RuntimeError(
                f"Не найден заголовок карточки ({MODAL_TITLE_SELECTOR}) для региона «{region}» "
                "— вёрстка могла измениться.")
        title_text = title_el.get_text(" ", strip=True)

        call_match = CALL_CENTER_RE.search(title_text)
        call_center = _clean_phone(call_match.group(1)) if call_match else ""

        contact_items = modal.select(CONTACT_ITEM_SELECTOR)
        if not contact_items:
            raise RuntimeError(
                f"Не найдено ни одного сотрудника ({CONTACT_ITEM_SELECTOR}) "
                f"в карточке региона «{region}» — вёрстка могла измениться.")

        leading_specialist = ""
        for item in contact_items:
            role_el = item.select_one(ROLE_SELECTOR)
            if not (role_el and LEADING_SPECIALIST_RE.search(role_el.get_text(strip=True))):
                continue
            phone_el = item.select_one(PHONE_SELECTOR)
            if phone_el and phone_el.get_text(strip=True):
                leading_specialist = _clean_phone(phone_el.get_text(strip=True))
                break

        if not call_center and not leading_specialist:
            raise RuntimeError(
                f"Для региона «{region}» не найден ни call-центр, ни ведущий специалист — "
                "телефон подставить нечем (Chamber.contact_phone вернёт пустую строку).")

        chambers.append({
            "region": region,
            "call_center": call_center,
            "leading_specialist": leading_specialist,
        })

    return chambers


def main() -> int:
    print(f"Загружаю {SOURCE_URL} ...")
    try:
        html = fetch_html()
    except requests.RequestException as e:
        print(f"ОШИБКА: не удалось загрузить страницу: {e}", file=sys.stderr)
        return 1

    try:
        chambers = parse_chambers(html)
    except RuntimeError as e:
        print(f"ОШИБКА разбора страницы: {e}", file=sys.stderr)
        return 1

    chambers.sort(key=lambda c: c["region"])

    with_call_center = sum(1 for c in chambers if c["call_center"])
    fallback_only = sum(1 for c in chambers if not c["call_center"] and c["leading_specialist"])

    OUTPUT_PATH.write_text(json.dumps(chambers, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Готово: {OUTPUT_PATH}")
    print(f"Палат найдено: {len(chambers)}")
    print(f"  с call-центром: {with_call_center}")
    print(f"  фолбэк на ведущего специалиста: {fallback_only}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
