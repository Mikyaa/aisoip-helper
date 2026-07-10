from core.rpchsi import Chamber, RpchsiDirectory


def test_contact_phone_prefers_call_center():
    c = Chamber(region="Алматы", call_center="+7 700 000 00 00", leading_specialist="+7 701 111 11 11")
    assert c.contact_phone == "+7 700 000 00 00"


def test_contact_phone_falls_back_to_leading_specialist_when_no_call_center():
    c = Chamber(region="Астана", call_center="", leading_specialist="+7 701 111 11 11")
    assert c.contact_phone == "+7 701 111 11 11"


def test_contact_phone_falls_back_when_call_center_is_blank_whitespace():
    c = Chamber(region="Шымкент", call_center="   ", leading_specialist="+7 702 222 22 22")
    assert c.contact_phone == "+7 702 222 22 22"


def test_contact_phone_empty_when_neither_present():
    c = Chamber(region="Атырау")
    assert c.contact_phone == ""


def test_directory_phone_for_uses_chamber_rule_without_touching_disk():
    directory = RpchsiDirectory.__new__(RpchsiDirectory)
    directory.chambers = [
        Chamber(region="Алматы", call_center="", leading_specialist="+7 701 111 11 11"),
        Chamber(region="Астана", call_center="+7 700 000 00 00"),
    ]
    assert directory.phone_for("Алматы") == "+7 701 111 11 11"
    assert directory.phone_for("Астана") == "+7 700 000 00 00"
    assert directory.phone_for("Караганда") == ""
