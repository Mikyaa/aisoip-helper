import logging

import pytest

from app.logging_setup import _PiiFilter


@pytest.fixture
def scrub():
    filt = _PiiFilter()

    def _apply(msg: str, *args) -> str:
        record = logging.LogRecord("aisoip.test", logging.INFO, __file__, 1, msg, args, None)
        filt.filter(record)
        return record.getMessage()

    return _apply


def test_filter_redacts_iin(scrub):
    assert scrub("Найден должник ИИН %s", "900101300007") == "Найден должник ИИН [ИИН СКРЫТ]"


def test_filter_redacts_doc_code(scrub):
    code = "8fb1dfc7-a003-4287-9961-9b13ea76e854"
    assert scrub("Проверка кода %s", code) == "Проверка кода [КОД СКРЫТ]"


def test_filter_leaves_ordinary_text_untouched(scrub):
    assert scrub("Поиск арестов завершён: найдено обременений=%d", 2) == \
        "Поиск арестов завершён: найдено обременений=2"


def test_filter_redacts_both_in_one_message(scrub):
    code = "8fb1dfc7-a003-4287-9961-9b13ea76e854"
    result = scrub("ИИН=%s код=%s", "900101300007", code)
    assert "900101300007" not in result
    assert code not in result
    assert result == "ИИН=[ИИН СКРЫТ] код=[КОД СКРЫТ]"
