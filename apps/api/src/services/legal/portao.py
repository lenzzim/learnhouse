"""Trava no servidor para comunidade e Caderno (N60).

Dependência de router: sem aceite atual dos termos (ou com menos de 16 anos) a
pessoa não usa as rotas da comunidade nem do Caderno. Contas antigas
(``legacy``) ainda leem, mas não escrevem, até aceitar.
"""

from datetime import date
from typing import Callable, Literal, Optional

from fastapi import Depends, HTTPException, Request
from sqlmodel.ext.asyncio.session import AsyncSession

from src.core.events.database import get_db_session
from src.db.users import APITokenUser, PublicUser
from src.security.auth import get_current_user
from src.services.legal import versoes
from src.services.legal.aceite import get_legal_status

_READ_METHODS = {"GET", "HEAD", "OPTIONS"}


def _error(code: str, message: str) -> HTTPException:
    return HTTPException(status_code=403, detail={"code": code, "message": message})


def subject_user_id(user) -> Optional[int]:
    """Quem responde pela ação: a pessoa da sessão ou a dona do token de API."""
    if isinstance(user, PublicUser):
        return user.id
    if isinstance(user, APITokenUser):
        return user.created_by_user_id or None
    return None


async def check_legal_access(
    db: AsyncSession,
    user_id: int,
    *,
    scope: Literal["read", "write"],
    today: Optional[date] = None,
) -> None:
    status = await get_legal_status(db, user_id, today)
    if status.state == "blocked_age":
        raise _error(versoes.ACCOUNT_BLOCKED_AGE, "É preciso ter 16 anos ou mais para usar o Discipulei.")
    if status.state == "pending" and (scope == "write" or not status.legacy):
        raise _error(
            versoes.TERMS_ACCEPTANCE_REQUIRED,
            "Aceite os Termos de uso e a Política de privacidade para continuar.",
        )


def legal_gate(area: Literal["community", "notes"]) -> Callable:
    async def _gate(
        request: Request,
        db: AsyncSession = Depends(get_db_session),
        current_user=Depends(get_current_user),
    ) -> None:
        user_id = subject_user_id(current_user)
        if user_id is None:
            return
        scope = "read" if area == "notes" or request.method in _READ_METHODS else "write"
        await check_legal_access(db, user_id, scope=scope)

    _gate.legal_gate_area = area  # type: ignore[attr-defined]
    return _gate
