from app.domain.redact import redact


def test_card_with_valid_luhn_is_redacted() -> None:
    assert redact("my card is 4111 1111 1111 1111 ok") == "my card is [redacted] ok"


def test_number_failing_luhn_is_kept() -> None:
    assert redact("order 1234 5678 9012 3456") == "order 1234 5678 9012 3456"


def test_ssn_is_redacted() -> None:
    assert redact("ssn 123-45-6789.") == "ssn [redacted]."


def test_short_numbers_kept() -> None:
    assert redact("forty dollars, reference 88213") == "forty dollars, reference 88213"
