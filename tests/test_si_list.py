"""
_format_si_list groups by ФИО, not by (ФИО, телефон): one person can have
several distinct phone numbers across detail rows (one per arrest/обременение
row on the same case), and those must land on the SAME line rather than
producing duplicate numbered entries for the same person.
"""
from ui.main_window import MainWindow


def test_single_si_with_two_phones_is_one_line_with_both_numbers():
    details = [
        {"si_fio": "Андабаева А.А.", "si_phone": "+7 701 111-11-11"},
        {"si_fio": "Андабаева А.А.", "si_phone": "+7 701 222-22-22"},
    ]
    result = MainWindow._format_si_list(details)

    assert result.count("ФИО СИ:") == 1
    assert "+7 701 111-11-11" in result
    assert "+7 701 222-22-22" in result
    assert "\n" not in result


def test_two_distinct_si_are_numbered_separately():
    details = [
        {"si_fio": "Андабаева А.А.", "si_phone": "+7 701 111-11-11"},
        {"si_fio": "Бекова Б.Б.", "si_phone": "+7 701 333-33-33"},
    ]
    result = MainWindow._format_si_list(details)

    assert "1. ФИО СИ: Андабаева А.А." in result
    assert "2. ФИО СИ: Бекова Б.Б." in result


def test_duplicate_rows_do_not_repeat_the_same_phone():
    details = [
        {"si_fio": "Андабаева А.А.", "si_phone": "+7 701 111-11-11"},
        {"si_fio": "Андабаева А.А.", "si_phone": "+7 701 111-11-11"},
    ]
    result = MainWindow._format_si_list(details)

    assert result.count("+7 701 111-11-11") == 1


def test_no_details_returns_placeholder():
    assert MainWindow._format_si_list([]) == "ФИО СИ: —\nТелефон СИ: —"
