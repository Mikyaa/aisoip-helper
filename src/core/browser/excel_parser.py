"""
Parse the «Детали» Excel (СИ ФИО + phone) downloaded from an arrest row.

FORMAT (confirmed from a real file, ИИН 880603300347):
  Sheet named after the обременение (e.g. "Арест на банковские счета").
  Row 1 headers:  Дата ареста | ФИО СИ | Адрес | Телефон | Номер ИП | Дата возбуждения
  Row 2+ data (all rows repeat the same СИ).

GOTCHA: files produced by the госсайт have a broken worksheet dimension
record. openpyxl read_only=True then mis-reads them (1 row / 1 col). We load
WITHOUT read_only (files are tiny). Columns are matched by HEADER NAME, not a
fixed index, so a column reorder on the site won't break us.
"""
from __future__ import annotations

import io
import logging
from dataclasses import dataclass

from openpyxl import load_workbook

from core.selectors import Selectors

logger = logging.getLogger("aisoip.excel_parser")


@dataclass
class ExcelData:
    si_fio: str = ""
    si_phone: str = ""
    si_address: str = ""
    ip_number: str = ""
    obremenenie: str = ""   # sheet title = type of обременение
    configured: bool = True
    error: str = ""


def _find_col(headers: list, needle: str) -> int | None:
    needle = needle.lower()
    for i, h in enumerate(headers):
        if h and needle in str(h).lower():
            return i
    return None


def parse(xlsx_bytes: bytes, selectors: Selectors | None = None) -> ExcelData:
    sec = selectors.section("excel") if selectors else {}
    fio_header = sec.get("fio_header", "ФИО СИ")
    phone_header = sec.get("phone_header", "Телефон")
    addr_header = sec.get("address_header", "Адрес")
    ip_header = sec.get("ip_header", "Номер ИП")

    # NOTE: read_only=False on purpose — the site's dimension record is broken.
    wb = load_workbook(io.BytesIO(xlsx_bytes), data_only=True)
    ws = wb.active

    headers = [c.value for c in ws[1]]
    ci_fio = _find_col(headers, fio_header)
    ci_phone = _find_col(headers, phone_header)
    ci_addr = _find_col(headers, addr_header)
    ci_ip = _find_col(headers, ip_header)

    if ci_fio is None or ci_phone is None:
        logger.warning("Не найдены колонки ФИО/Телефон в Excel (лист=%s)", ws.title)
        return ExcelData(configured=True,
                         error="Не найдены колонки ФИО/Телефон в Excel")

    first = [c.value for c in ws[2]] if ws.max_row >= 2 else []

    def cell(i):
        return str(first[i]).strip() if (i is not None and i < len(first) and first[i]) else ""

    logger.info("Excel разобран (лист=%s)", ws.title)
    return ExcelData(
        si_fio=cell(ci_fio),
        si_phone=cell(ci_phone),
        si_address=cell(ci_addr),
        ip_number=cell(ci_ip),
        obremenenie=ws.title,
        configured=True,
    )
