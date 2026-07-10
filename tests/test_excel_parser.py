from pathlib import Path

from core.browser.excel_parser import parse

FIXTURE = Path(__file__).parent / "fixtures" / "sample_detail.xlsx"


def test_parse_reads_columns_by_header_name():
    data = parse(FIXTURE.read_bytes())
    assert data.error == ""
    assert data.si_fio == "Иванов Иван Иванович"
    assert data.si_phone == "+7 700 123 45 67"
    assert data.si_address == "г. Алматы, ул. Абая 1"
    assert data.ip_number == "ИП-000123"
    assert data.obremenenie == "Арест на банковские счета"


def test_parse_missing_required_columns_reports_error():
    from openpyxl import Workbook
    import io

    wb = Workbook()
    ws = wb.active
    ws.append(["Дата ареста", "Адрес"])  # no ФИО СИ / Телефон columns
    ws.append(["01.02.2024", "г. Алматы"])
    buf = io.BytesIO()
    wb.save(buf)

    data = parse(buf.getvalue())
    assert data.error != ""
    assert data.si_fio == ""
