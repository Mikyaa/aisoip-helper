"""
Поиск по ИИН на find-arrest.

Now mostly implementable (table shape + Excel format confirmed). The ONE live
unknown left is the search form's submit button selector — set it in
selectors.yaml (arrest_search.submit) after checking a live page in Phase 0.

Flow:
  1. goto url, fill ИИН into `form.v-form input[type='text']`, click submit.
  2. wait for #arests-table.
  3. read rows: for each, cell "Статус". If NO row == "Да" -> BRANCH_NO_ARREST.
  4. if arrests exist -> for each "Да" row, click its «Детали» button, catch the
     download, parse Excel -> collect СИ (ФИО+phone). -> BRANCH_HAS_ARREST.

NOTE: a debtor can have SEVERAL «Да» rows (банк.счета / Е-Нотариат / транспорт),
each with its own Excel/СИ. We collect them all; the UI decides how to present.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

from app.constants import BRANCH_HAS_ARREST, BRANCH_NO_ARREST
from core.browser.driver import BrowserSession, ensure_russian_language, log_stage_duration
from core.browser.excel_parser import ExcelData, parse as parse_excel
from core.selectors import Selectors

logger = logging.getLogger("aisoip.arrest_search")


@dataclass
class ArrestResult:
    branch: str
    details: list[ExcelData] = field(default_factory=list)  # one per «Да» row
    obremeneniya_yes: list[str] = field(default_factory=list)
    error: str | None = None

    @property
    def primary(self) -> ExcelData | None:
        return self.details[0] if self.details else None


def search(iin: str, selectors: Selectors, timeout_ms: int, headless: bool) -> ArrestResult:
    sec = selectors.section("arrest_search")
    url = sec.get("url", "")
    input_sel = sec.get("input", "form.v-form input[type='text']")
    submit_sel = sec.get("submit", "")
    table_sel = sec.get("result_table", "#arests-table")
    yes_text = sec.get("status_yes_text", "Да")
    details_name = sec.get("details_button_name", "Детали")

    if not url:
        logger.error("Поиск арестов: URL не настроен в selectors.yaml")
        return ArrestResult(BRANCH_NO_ARREST, error="URL не настроен в selectors.yaml")
    if not submit_sel:
        logger.error("Поиск арестов: не задан селектор кнопки поиска (arrest_search.submit)")
        return ArrestResult(BRANCH_NO_ARREST,
                            error="Не задан селектор кнопки поиска (arrest_search.submit) — Phase 0")

    with BrowserSession(timeout_ms=timeout_ms, headless=headless) as bs:
        page = bs.page
        with log_stage_duration("goto"):
            # domcontentloaded, not the (default) full "load" — aisoip.adilet.gov.kz
            # is a heavy Vuetify app, and everything below already waits for its
            # own element (wait_for_selector on the table/input), so there's no
            # need to sit through goto() waiting for every last network idle.
            page.goto(url, wait_until="domcontentloaded")
        ensure_russian_language(page)  # times itself ("язык")
        page.fill(input_sel, iin)
        _click_submit(page, submit_sel)
        with log_stage_duration("ожидание таблицы"):
            page.wait_for_selector(table_sel)

        rows = page.locator(f"{table_sel} tbody tr")
        yes_row_indexes, obremeneniya = [], []
        for i in range(rows.count()):
            cells = rows.nth(i).locator("td")
            if cells.count() < 2:
                continue
            vid = cells.nth(0).inner_text().strip()
            status = cells.nth(1).inner_text().strip()
            if status == yes_text:
                yes_row_indexes.append(i)
                obremeneniya.append(vid)

        if not yes_row_indexes:
            logger.info("Поиск арестов завершён: арестов не найдено")
            return ArrestResult(BRANCH_NO_ARREST)

        details: list[ExcelData] = []
        with log_stage_duration("скачивание Excel"):
            for i in yes_row_indexes:
                btn = rows.nth(i).get_by_role("button", name=details_name)
                with page.expect_download() as di:
                    btn.click()
                download = di.value
                xlsx_bytes = _read_download(download)
                details.append(parse_excel(xlsx_bytes, selectors))

        logger.info("Поиск арестов завершён: найдено обременений=%d", len(obremeneniya))
        return ArrestResult(BRANCH_HAS_ARREST, details=details,
                            obremeneniya_yes=obremeneniya)


def _click_submit(page, submit_sel: str) -> None:
    """Click the «Найти» button. `submit_sel` is either a CSS selector, or,
    prefixed with "text=", a button name to click role-based (same approach
    as the «Детали» button below — robust against generic/shared CSS classes)."""
    if submit_sel.startswith("text="):
        page.get_by_role("button", name=submit_sel[len("text="):]).click()
    else:
        page.click(submit_sel)


def _read_download(download) -> bytes:
    """Read a Playwright download into memory (no persistent temp on disk)."""
    import tempfile, os
    path = download.path()
    if path:
        with open(path, "rb") as f:
            return f.read()
    # fallback: save to a temp file, read, delete
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".xlsx")
    tmp.close()
    download.save_as(tmp.name)
    with open(tmp.name, "rb") as f:
        data = f.read()
    os.unlink(tmp.name)
    return data
