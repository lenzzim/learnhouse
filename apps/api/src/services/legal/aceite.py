"""Situação legal da conta e aceite de termos/privacidade (N60).

O aceite é por usuário, em tabela append-only. A idade vem só de
``User.birth_month``; menor de 16 nunca ganha linha de aceite. As versões são
lidas de ``versoes`` por atributo do módulo, em tempo de chamada.
"""

from datetime import date, datetime, timezone
from typing import Optional

from fastapi import HTTPException
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.db.legal import LegalStatusRead, TermsAccept, TermsAcceptance
from src.db.users import User
from src.services.communities.consentimento import meets_min_age, parse_birth_month
from src.services.demo.flags import DEMO_SIGNUP_METHOD
from src.services.legal import versoes


def _error(status_code: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"code": code, "message": message})


def is_legacy(user: User) -> bool:
    return bool(user.terms_legacy) or user.signup_method == DEMO_SIGNUP_METHOD


async def _get_user(db: AsyncSession, user_id: int) -> User:
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")
    return user


async def _latest_acceptance(db: AsyncSession, user_id: int) -> Optional[TermsAcceptance]:
    result = await db.execute(
        select(TermsAcceptance)
        .where(TermsAcceptance.user_id == user_id)
        .order_by(TermsAcceptance.id.desc())  # type: ignore[attr-defined]
        .limit(1)
    )
    return result.scalars().first()


def _build_status(user: User, latest: Optional[TermsAcceptance], today: date) -> LegalStatusRead:
    current = (
        latest is not None
        and latest.terms_version == versoes.TERMS_VERSION
        and latest.privacy_version == versoes.PRIVACY_VERSION
        and latest.faith_consent is True
    )
    if user.birth_month and not meets_min_age(user.birth_month, today):
        state = "blocked_age"
    elif current and user.birth_month:
        state = "ok"
    else:
        state = "pending"
    return LegalStatusRead(
        state=state,
        needs_age=user.birth_month is None,
        legacy=is_legacy(user),
        terms_version=versoes.TERMS_VERSION,
        privacy_version=versoes.PRIVACY_VERSION,
        accepted_terms_version=latest.terms_version if latest else None,
        accepted_privacy_version=latest.privacy_version if latest else None,
    )


async def get_legal_status(db: AsyncSession, user_id: int, today: Optional[date] = None) -> LegalStatusRead:
    user = await _get_user(db, user_id)
    latest = await _latest_acceptance(db, user_id)
    return _build_status(user, latest, today or date.today())


async def accept_terms(
    db: AsyncSession, user_id: int, data: TermsAccept, today: Optional[date] = None
) -> LegalStatusRead:
    today = today or date.today()
    user = await _get_user(db, user_id)

    if data.terms_version != versoes.TERMS_VERSION or data.privacy_version != versoes.PRIVACY_VERSION:
        raise _error(409, versoes.TERMS_VERSION_OUTDATED, "Os termos foram atualizados. Recarregue e leia a nova versão.")
    if data.faith_consent is not True:
        raise _error(422, versoes.FAITH_CONSENT_REQUIRED, "É preciso ciência de que o Discipulei é uma plataforma de conteúdo cristão.")

    if not user.birth_month:
        if not data.birth_month:
            raise _error(422, versoes.BIRTH_MONTH_REQUIRED, "Informe o mês e o ano de nascimento.")
        try:
            parse_birth_month(data.birth_month, today)
        except ValueError:
            raise _error(422, versoes.BIRTH_MONTH_REQUIRED, "Mês e ano de nascimento inválidos (use AAAA-MM).")
        user.birth_month = data.birth_month
        db.add(user)

    if not meets_min_age(user.birth_month, today):
        await db.commit()
        latest = await _latest_acceptance(db, user_id)
        return _build_status(user, latest, today)

    row = TermsAcceptance(
        user_id=user_id,
        terms_version=versoes.TERMS_VERSION,
        privacy_version=versoes.PRIVACY_VERSION,
        faith_consent=True,
        accepted_at=datetime.now(timezone.utc).isoformat(),
    )
    db.add(row)
    await db.commit()
    return _build_status(user, row, today)
