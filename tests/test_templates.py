from core.templates import TemplateStore


def make_store(signature_format: str) -> TemplateStore:
    # Bypass __init__ (it calls load(), which touches the real %APPDATA% files)
    # since render() only depends on signature_format.
    store = TemplateStore.__new__(TemplateStore)
    store.signature_format = signature_format
    store.themes = []
    return store


def test_render_fills_signature_from_profile_fio_and_config_defaults():
    # fio comes from the operator's profile; position/phone/email come from
    # config.ini [signature] (org-wide standard, not operator-editable — see
    # ProfileDialog/Config.signature_defaults) and are passed in separately.
    store = make_store("{position} {fio}\nтел.: {phone}\ne-mail: {email}")
    profile = {"fio": "Иванов И.И."}
    signature_defaults = {"position": "Ведущий специалист",
                           "phone": "+7 700 000 00 00", "email": "ivanov@example.kz"}
    body = "Добрый день!\n{signature}"
    result = store.render(body, profile=profile, signature_defaults=signature_defaults)
    assert "Ведущий специалист Иванов И.И." in result
    assert "+7 700 000 00 00" in result
    assert "ivanov@example.kz" in result
    assert "{signature}" not in result


def test_render_without_profile_leaves_signature_placeholder():
    store = make_store("{position} {fio}")
    result = store.render("Текст {signature}", profile=None)
    assert result == "Текст {signature}"


def test_render_fills_context_labels():
    store = make_store("{position} {fio}")
    body = "ФИО СИ: [ФИО СИ], телефон: [Телефон из Excel]"
    result = store.render(body, context={"[ФИО СИ]": "Петров П.П.", "[Телефон из Excel]": "+7 701 234 56 78"})
    assert result == "ФИО СИ: Петров П.П., телефон: +7 701 234 56 78"


def test_render_leaves_unresolved_placeholders_verbatim():
    store = make_store("{position} {fio}")
    body = "[Телефон Call-центра РПЧСИ] {signature}"
    result = store.render(body)
    assert result == "[Телефон Call-центра РПЧСИ] {signature}"
