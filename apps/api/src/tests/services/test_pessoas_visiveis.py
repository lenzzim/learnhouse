"""Regras puras do aceite de "Pessoas visíveis" (N55, etapa 1)."""

from datetime import date

import pytest

from src.services.communities.consentimento import (
    ADULT_AGE,
    CONSENT_VERSION,
    is_adult,
    parse_birth_month,
)


def test_constants():
    assert CONSENT_VERSION == 1
    assert ADULT_AGE == 18


def test_is_adult_requires_month_after_18th_birthday():
    assert is_adult("2008-12", date(2026, 12, 14)) is False
    assert is_adult("2008-12", date(2027, 1, 1)) is True
    assert is_adult("2008-11", date(2026, 12, 14)) is True


def test_is_adult_false_when_missing_or_invalid():
    assert is_adult(None, date(2026, 12, 14)) is False
    assert is_adult("", date(2026, 12, 14)) is False
    assert is_adult("abc", date(2026, 12, 14)) is False


def test_parse_birth_month_ok():
    assert parse_birth_month("2008-05") == (2008, 5)


@pytest.mark.parametrize("value", ["2026-13", "2999-01", "19-05", "2026/05", "2026-00", "1899-12"])
def test_parse_birth_month_rejects_invalid(value):
    with pytest.raises(ValueError):
        parse_birth_month(value)
