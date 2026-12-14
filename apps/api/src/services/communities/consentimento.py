"""Regras puras do aceite de "Pessoas visíveis" (N55, etapa 1).

Sem acesso a banco. A maioridade vem só de ``AAAA-MM`` e é conservadora:
adulto apenas a partir do mês seguinte ao do 18º aniversário.
"""

import re
from datetime import date
from typing import Optional, Tuple

CONSENT_VERSION: int = 1
ADULT_AGE: int = 18

_BIRTH_MONTH_RE = re.compile(r"^(\d{4})-(\d{2})$")
_MIN_YEAR = 1900


def parse_birth_month(value: str) -> Tuple[int, int]:
    """Valida ``AAAA-MM`` e devolve ``(ano, mês)``; ``ValueError`` se inválido."""
    match = _BIRTH_MONTH_RE.match(value or "")
    if not match:
        raise ValueError("birth_month deve ser AAAA-MM")
    year, month = int(match.group(1)), int(match.group(2))
    if not 1 <= month <= 12:
        raise ValueError("mês inválido")
    today = date.today()
    if year < _MIN_YEAR or year > today.year:
        raise ValueError("ano inválido")
    if (year, month) > (today.year, today.month):
        raise ValueError("data no futuro")
    return year, month


def is_adult(birth_month: Optional[str], today: date) -> bool:
    """Adulto só no mês seguinte ao do 18º aniversário; ausente/inválido = não."""
    if not birth_month:
        return False
    try:
        year, month = parse_birth_month(birth_month)
    except ValueError:
        return False
    return (today.year * 12 + today.month) - (year * 12 + month) >= ADULT_AGE * 12 + 1
