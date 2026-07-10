from core.validators import is_valid_iin


def test_valid_iin_normal_control_digit():
    # Control digit resolved on the first pass (weights W1), no fallback needed.
    assert is_valid_iin("900101300007") is True


def test_valid_iin_control_digit_10_uses_fallback_weights():
    # W1 pass lands on control == 10, so the real digit comes from the W2 fallback pass.
    assert is_valid_iin("900101300811") is True


def test_invalid_iin_wrong_control_digit():
    assert is_valid_iin("900101300006") is False


def test_invalid_iin_wrong_length():
    assert is_valid_iin("12345") is False
    assert is_valid_iin("1234567890123") is False


def test_invalid_iin_non_digit():
    assert is_valid_iin("9001013000AB") is False


def test_invalid_iin_empty_or_none():
    assert is_valid_iin("") is False
    assert is_valid_iin(None) is False
