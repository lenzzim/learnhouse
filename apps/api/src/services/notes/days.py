"""Dia a que uma nota pertence (página do dia do Caderno).

Regra aprovada (design §6.9): o Tempo com Deus pertence ao seu ``tcd_date``;
as outras notas, ao dia da propriedade ``data``/``date`` quando ela traz uma
data válida ``AAAA-MM-DD``; senão, ao dia local em que foram criadas.
"""

from datetime import date, datetime, timedelta
from typing import Iterable, Optional
from zoneinfo import ZoneInfo

DEFAULT_TZ = "America/Sao_Paulo"
DATE_PROPERTY_KEYS = ("data", "date")
_MAX_LOCAL_DRIFT = timedelta(days=1)


def _valid_iso_date(value: object) -> Optional[date]:
    if not isinstance(value, str) or len(value) != 10:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def date_from_properties(properties: Optional[Iterable[dict]]) -> Optional[str]:
    """Primeira propriedade ``data``/``date`` (caixa ignorada) com data válida."""
    for item in properties or []:
        if not isinstance(item, dict):
            continue
        key = str(item.get("key", "")).strip().lower()
        if key in DATE_PROPERTY_KEYS:
            parsed = _valid_iso_date(str(item.get("value", "")).strip())
            if parsed:
                return parsed.isoformat()
    return None


def creation_day(local_date: Optional[str], created_at_iso: str) -> str:
    """Dia local da criação.

    Aceita a data local enviada pelo cliente se ela estiver a no máximo um dia
    da data UTC de ``created_at``; senão usa ``created_at`` no fuso padrão.
    """
    try:
        created = datetime.fromisoformat(created_at_iso)
    except (TypeError, ValueError):
        # Datas antigas fora do padrão ISO: vale o momento atual.
        created = datetime.now(ZoneInfo("UTC"))
    local = _valid_iso_date(local_date)
    if local and abs(local - created.date()) <= _MAX_LOCAL_DRIFT:
        return local.isoformat()
    if created.tzinfo is None:
        created = created.replace(tzinfo=ZoneInfo("UTC"))
    return created.astimezone(ZoneInfo(DEFAULT_TZ)).date().isoformat()


def note_day(kind: str, tcd_date: Optional[str], properties: Optional[Iterable[dict]], created_day: str) -> str:
    if kind == "tcd" and tcd_date:
        return tcd_date
    return date_from_properties(properties) or created_day
