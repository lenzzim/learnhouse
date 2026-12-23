"""Aceite de "Pessoas visíveis" (N55, etapa 1).

A parte pura (``parse_birth_month``, ``is_adult``) não acessa banco. A
maioridade vem só de ``AAAA-MM`` e é conservadora: adulto apenas a partir do
mês seguinte ao do 18º aniversário. Menor (ou sem idade) nunca ganha linha de
aceite nem aparece. ``social.py`` importa este módulo, então os helpers dele
(``_require_member``, ``_now``) são importados de forma tardia, nas funções.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Iterable, Optional, Set, Tuple

from fastapi import HTTPException
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.db.communities.social import (
    CommunityProfile,
    CommunityProfileConsent,
    ConsentAccept,
    ConsentRead,
)
from src.db.user_organizations import UserOrganization
from src.db.users import User
from src.services.legal import versoes

CONSENT_VERSION: int = 1
ADULT_AGE: int = 18
MIN_SIGNUP_AGE: int = 16

_BIRTH_MONTH_RE = re.compile(r"([0-9]{4})-([0-9]{2})")
_MIN_YEAR = 1900


def parse_birth_month(value: str, today: Optional[date] = None) -> Tuple[int, int]:
    """Valida ``AAAA-MM`` e devolve ``(ano, mês)``; ``ValueError`` se inválido."""
    if not isinstance(value, str):
        raise ValueError("birth_month deve ser AAAA-MM")
    match = _BIRTH_MONTH_RE.fullmatch(value)
    if not match:
        raise ValueError("birth_month deve ser AAAA-MM")
    year, month = int(match.group(1)), int(match.group(2))
    if not 1 <= month <= 12:
        raise ValueError("mês inválido")
    today = today or date.today()
    if year < _MIN_YEAR or year > today.year:
        raise ValueError("ano inválido")
    if (year, month) > (today.year, today.month):
        raise ValueError("data no futuro")
    return year, month


def parse_birth_date(birth_month: str, birth_day: int, today: Optional[date] = None) -> date:
    """Valida ``AAAA-MM`` + dia e devolve a data; ``ValueError`` se não for data real ou for futura."""
    today = today or date.today()
    year, month = parse_birth_month(birth_month, today)
    if isinstance(birth_day, bool) or not isinstance(birth_day, int):
        raise ValueError("dia inválido")
    try:
        born = date(year, month, birth_day)
    except (ValueError, OverflowError):
        raise ValueError("dia inválido")
    if born > today:
        raise ValueError("data no futuro")
    return born


MSG_DATA_OBRIGATORIA = "Informe o dia, o mês e o ano de nascimento."
MSG_DATA_INVALIDA = "Data de nascimento inválida."


def exigir_data_completa(birth_month: Optional[str], birth_day: Optional[int], today: Optional[date] = None) -> None:
    """Exige dia, mês e ano formando data real; 422 ``BIRTH_MONTH_REQUIRED`` se faltar ou for inválida."""
    if not birth_month or birth_day is None:
        detail = {"code": versoes.BIRTH_MONTH_REQUIRED, "message": MSG_DATA_OBRIGATORIA}
        raise HTTPException(status_code=422, detail=detail)
    try:
        parse_birth_date(birth_month, birth_day, today)
    except ValueError:
        detail = {"code": versoes.BIRTH_MONTH_REQUIRED, "message": MSG_DATA_INVALIDA}
        raise HTTPException(status_code=422, detail=detail)


def _age_reached(
    birth_month: Optional[str], today: date, birth_day: Optional[int], years: int
) -> bool:
    """``years`` completos. Com dia válido: idade exata (completa no próprio dia; 29/02 em ano
    não bissexto completa em 01/03). Sem dia ou dia inválido: mês seguinte ao aniversário."""
    if not birth_month:
        return False
    try:
        year, month = parse_birth_month(birth_month, today)
    except ValueError:
        return False
    if birth_day is not None:
        try:
            born = parse_birth_date(birth_month, birth_day, today)
        except ValueError:
            pass
        else:
            age = today.year - born.year - ((today.month, today.day) < (born.month, born.day))
            return age >= years
    return (today.year * 12 + today.month) - (year * 12 + month) >= years * 12 + 1


def is_adult(birth_month: Optional[str], today: date, birth_day: Optional[int] = None) -> bool:
    """Adulto: com dia, 18 anos exatos; sem dia, só no mês seguinte ao do 18º aniversário."""
    return _age_reached(birth_month, today, birth_day, ADULT_AGE)


def meets_min_age(birth_month: Optional[str], today: date, birth_day: Optional[int] = None) -> bool:
    """Idade mínima de cadastro (16): com dia, exata; sem dia, mês seguinte ao 16º aniversário."""
    return _age_reached(birth_month, today, birth_day, MIN_SIGNUP_AGE)


# ---------------------------------------------------------------------------
# Serviço
# ---------------------------------------------------------------------------


async def _get_user(db: AsyncSession, user_id: int) -> User:
    user = (await db.execute(select(User).where(User.id == user_id))).scalars().first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


async def _get_consent(db: AsyncSession, user_id: int, org_id: int) -> Optional[CommunityProfileConsent]:
    return (await db.execute(
        select(CommunityProfileConsent).where(
            CommunityProfileConsent.user_id == user_id, CommunityProfileConsent.org_id == org_id
        )
    )).scalars().first()


async def _get_profile(db: AsyncSession, user_id: int, org_id: int) -> Optional[CommunityProfile]:
    return (await db.execute(
        select(CommunityProfile).where(CommunityProfile.user_id == user_id, CommunityProfile.org_id == org_id)
    )).scalars().first()


def _read(user: User, consent: Optional[CommunityProfileConsent]) -> ConsentRead:
    birth_month = user.birth_month
    if not birth_month:
        state = "needs_age"
    elif not is_adult(birth_month, date.today(), user.birth_day):
        state = "underage"
    elif consent is None or consent.version != CONSENT_VERSION:
        state = "pending"
    elif consent.revoked_at:
        state = "revoked"
    else:
        state = "accepted"
    return ConsentRead(state=state, version=CONSENT_VERSION, birth_month=birth_month)


async def get_consent_status(db: AsyncSession, current_user, org_id: int) -> ConsentRead:
    from src.services.communities.social import _require_member

    user_id = await _require_member(db, current_user, org_id)
    user = await _get_user(db, user_id)
    return _read(user, await _get_consent(db, user_id, org_id))


async def accept_consent(db: AsyncSession, current_user, org_id: int, data: ConsentAccept) -> ConsentRead:
    from src.services.communities.social import _now, _require_member

    user_id = await _require_member(db, current_user, org_id)
    user = await _get_user(db, user_id)

    if data.birth_month is not None or data.birth_day is not None:
        month = data.birth_month if data.birth_month is not None else user.birth_month
        try:
            parse_birth_month(user.birth_month or "")
            stored_ok = True
        except ValueError:
            stored_ok = False
        if data.birth_day is not None or not stored_ok:
            # Sem data guardada, só mês não basta (igual ao aceite e ao cadastro).
            exigir_data_completa(month, data.birth_day)
        else:
            try:
                parse_birth_month(month)
            except ValueError:
                detail = {"code": versoes.BIRTH_MONTH_REQUIRED, "message": MSG_DATA_INVALIDA}
                raise HTTPException(status_code=422, detail=detail)
        if user.birth_month != month:
            user.birth_day = None  # dia antigo não vale para outro mês
        user.birth_month = month
        if data.birth_day is not None:
            user.birth_day = data.birth_day
        db.add(user)

    consent = await _get_consent(db, user_id, org_id)
    profile = await _get_profile(db, user_id, org_id)

    if not user.birth_month:
        await db.commit()
        return _read(user, consent)

    if not is_adult(user.birth_month, date.today(), user.birth_day):
        # Menor: guarda só a idade; nunca aceite, e some das Pessoas.
        if profile is not None:
            profile.visible = False
            db.add(profile)
        await db.commit()
        return _read(user, consent)

    if consent is None:
        consent = CommunityProfileConsent(user_id=user_id, org_id=org_id, version=CONSENT_VERSION)
    consent.version = CONSENT_VERSION
    consent.accepted_at = _now()
    if not consent.first_accepted_at:
        consent.first_accepted_at = consent.accepted_at
    consent.revoked_at = None
    db.add(consent)
    if profile is None:
        profile = CommunityProfile(user_id=user_id, org_id=org_id, visible=True, bio="", creation_date=_now())
    else:
        profile.visible = True
    db.add(profile)
    await db.commit()
    return _read(user, consent)


async def revoke_consent(db: AsyncSession, current_user, org_id: int) -> ConsentRead:
    from src.services.communities.social import _now, _require_member

    user_id = await _require_member(db, current_user, org_id)
    user = await _get_user(db, user_id)
    consent = await _get_consent(db, user_id, org_id)
    if consent is not None:
        consent.revoked_at = _now()
        db.add(consent)
    profile = await _get_profile(db, user_id, org_id)
    if profile is not None:
        profile.visible = False
        db.add(profile)
    await db.commit()
    return _read(user, consent)


async def consented_user_ids(
    db: AsyncSession,
    org_id: int,
    user_ids: Optional[Iterable[int]] = None,
    today: Optional[date] = None,
) -> Set[int]:
    """Quem tem aceite vigente: versão atual, não revogado, adulto e ainda membro."""
    today = today or date.today()
    stmt = (
        select(User.id, User.birth_month, User.birth_day)
        .join(CommunityProfileConsent, CommunityProfileConsent.user_id == User.id)
        .join(
            UserOrganization,
            (UserOrganization.user_id == User.id) & (UserOrganization.org_id == CommunityProfileConsent.org_id),
        )
        .where(
            CommunityProfileConsent.org_id == org_id,
            CommunityProfileConsent.version == CONSENT_VERSION,
            CommunityProfileConsent.revoked_at.is_(None),  # type: ignore[union-attr]
        )
    )
    if user_ids is not None:
        ids = list(user_ids)
        if not ids:
            return set()
        stmt = stmt.where(User.id.in_(ids))  # type: ignore[attr-defined]
    rows = (await db.execute(stmt)).all()
    return {uid for uid, birth_month, birth_day in rows if is_adult(birth_month, today, birth_day)}
