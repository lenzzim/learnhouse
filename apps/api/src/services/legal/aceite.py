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
from src.db.users import User, UserCreate
from src.services.communities.consentimento import meets_min_age, parse_birth_date, parse_birth_month
from src.services.demo.flags import DEMO_SIGNUP_METHOD
from src.services.legal import versoes


def _error(status_code: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"code": code, "message": message})


def is_legacy(user: User) -> bool:
    return bool(user.terms_legacy) or user.signup_method == DEMO_SIGNUP_METHOD


def _birth_known(value: Optional[str], today: date) -> bool:
    """Mês de nascimento informado e válido; inválido conta como não informado."""
    if not value:
        return False
    try:
        parse_birth_month(value, today)
    except ValueError:
        return False
    return True


MSG_DATA_OBRIGATORIA = "Informe o dia, o mês e o ano de nascimento."
MSG_DATA_INVALIDA = "Data de nascimento inválida."


def _birthday(user: User, today: date) -> Optional[str]:
    """``MM-DD`` quando há mês e dia válidos e formando data real; senão ``None``."""
    if not user.birth_month or user.birth_day is None:
        return None
    try:
        born = parse_birth_date(user.birth_month, user.birth_day, today)
    except ValueError:
        return None
    return f"{born.month:02d}-{born.day:02d}"


def _full_date(birth_month: Optional[str], birth_day: Optional[int], today: date) -> None:
    """Exige data completa e real (dia, mês e ano); 422 se faltar ou for inválida."""
    if not birth_month or birth_day is None:
        raise _error(422, versoes.BIRTH_MONTH_REQUIRED, MSG_DATA_OBRIGATORIA)
    try:
        parse_birth_date(birth_month, birth_day, today)
    except ValueError:
        raise _error(422, versoes.BIRTH_MONTH_REQUIRED, MSG_DATA_INVALIDA)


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
    known = _birth_known(user.birth_month, today)
    if known and not meets_min_age(user.birth_month, today, user.birth_day):
        state = "blocked_age"
    elif current and known:
        state = "ok"
    else:
        state = "pending"
    birthday = _birthday(user, today) if known else None
    return LegalStatusRead(
        state=state,
        needs_age=not known,
        legacy=is_legacy(user),
        terms_version=versoes.TERMS_VERSION,
        privacy_version=versoes.PRIVACY_VERSION,
        accepted_terms_version=latest.terms_version if latest else None,
        accepted_privacy_version=latest.privacy_version if latest else None,
        birth_day_known=birthday is not None,
        birthday=birthday,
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

    if not _birth_known(user.birth_month, today):
        _full_date(data.birth_month, data.birth_day, today)
        user.birth_month = data.birth_month
        user.birth_day = data.birth_day
        db.add(user)

    if not meets_min_age(user.birth_month, today, user.birth_day):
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


async def set_birth_day(
    db: AsyncSession, user_id: int, birth_day: int, today: Optional[date] = None
) -> LegalStatusRead:
    """Grava o dia de quem já tem mês/ano; não altera ``birth_month``. Pode ser chamado de novo para corrigir."""
    today = today or date.today()
    user = await _get_user(db, user_id)
    if not _birth_known(user.birth_month, today):
        raise _error(422, versoes.BIRTH_MONTH_REQUIRED, MSG_DATA_OBRIGATORIA)
    _full_date(user.birth_month, birth_day, today)
    user.birth_day = birth_day
    db.add(user)
    await db.commit()
    latest = await _latest_acceptance(db, user_id)
    return _build_status(user, latest, today)


def validate_signup_legal(data: UserCreate, today: Optional[date] = None) -> None:
    """Valida idade, versões vigentes e ciência da fé no cadastro por e-mail.

    Roda antes de ``create_user``: se levantar, nenhuma conta é criada.
    """
    today = today or date.today()
    _full_date(data.birth_month, data.birth_day, today)
    if not meets_min_age(data.birth_month, today, data.birth_day):
        raise _error(422, versoes.UNDER_MIN_AGE, "É preciso ter 16 anos ou mais para criar uma conta.")
    if data.terms_version != versoes.TERMS_VERSION or data.privacy_version != versoes.PRIVACY_VERSION:
        raise _error(409, versoes.TERMS_VERSION_OUTDATED, "Os termos foram atualizados. Recarregue e leia a nova versão.")
    if data.faith_consent is not True:
        raise _error(422, versoes.FAITH_CONSENT_REQUIRED, "É preciso ciência de que o Discipulei é uma plataforma de conteúdo cristão.")


async def record_signup_acceptance(db: AsyncSession, user_id: int, data: UserCreate) -> None:
    """Grava o mês de nascimento e a linha de aceite da conta recém-criada."""
    user = await _get_user(db, user_id)
    user.birth_month = data.birth_month
    user.birth_day = data.birth_day
    db.add(user)
    db.add(
        TermsAcceptance(
            user_id=user_id,
            terms_version=versoes.TERMS_VERSION,
            privacy_version=versoes.PRIVACY_VERSION,
            faith_consent=True,
            accepted_at=datetime.now(timezone.utc).isoformat(),
        )
    )
    await db.commit()
