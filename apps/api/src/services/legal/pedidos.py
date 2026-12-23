"""Pedido de exclusão de conta e aviso aos administradores (N60).

O titular só registra, consulta e cancela o pedido. Quem conclui é um
administrador da organização (ou superadmin), em outra etapa.
"""

import asyncio
import html
import logging
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import func
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.db.legal import AccountDeletionRequest, AdminDeletionRequestRead, DeletionRequestRead
from src.db.organizations import Organization
from src.db.user_organizations import UserOrganization
from src.db.users import User
from src.security.rbac.constants import ADMIN_ROLE_ID
from src.security.superadmin import is_user_superadmin
from src.services.legal import versoes

logger = logging.getLogger(__name__)

PAINEL_PATH = "/dash/users/settings/exclusoes"
VALID_STATUSES = ("pending", "done", "canceled")


def _error(status_code: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"code": code, "message": message})


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _read(row: AccountDeletionRequest) -> DeletionRequestRead:
    return DeletionRequestRead(
        request_uuid=row.request_uuid,
        status=row.status,
        requested_at=row.requested_at,
        canceled_at=row.canceled_at,
        concluded_at=row.concluded_at,
    )


async def _pending(db: AsyncSession, user_id: int) -> Optional[AccountDeletionRequest]:
    return (
        await db.execute(
            select(AccountDeletionRequest)
            .where(AccountDeletionRequest.user_id == user_id, AccountDeletionRequest.status == "pending")
            .order_by(AccountDeletionRequest.id.desc())  # type: ignore[attr-defined]
        )
    ).scalars().first()


async def _admins_to_notify(db: AsyncSession, user_id: int) -> list[tuple[Organization, list[str]]]:
    """Administradores verificados (role 1) de cada organização da pessoa."""
    orgs = (
        await db.execute(
            select(Organization)
            .join(UserOrganization, UserOrganization.org_id == Organization.id)
            .where(UserOrganization.user_id == user_id)
        )
    ).scalars().all()
    result = []
    for org in orgs:
        emails = (
            await db.execute(
                select(User.email)
                .join(UserOrganization, UserOrganization.user_id == User.id)
                .where(
                    UserOrganization.org_id == org.id,
                    UserOrganization.role_id == ADMIN_ROLE_ID,
                    User.email_verified.is_(True),  # type: ignore[attr-defined]
                    User.id != user_id,
                )
            )
        ).scalars().all()
        if emails:
            result.append((org, [e for e in emails if e]))
    return result


async def request_deletion(db: AsyncSession, user_id: int) -> DeletionRequestRead:
    existing = await _pending(db, user_id)
    if existing:
        return _read(existing)

    row = AccountDeletionRequest(
        request_uuid=f"delreq_{uuid.uuid4()}",
        user_id=user_id,
        status="pending",
        requested_at=_now(),
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)

    user = await db.get(User, user_id)
    username = user.username if user else ""
    try:
        from src.services.nudges.links import org_base_url

        for org, emails in await _admins_to_notify(db, user_id):
            base = await org_base_url(org.slug, db, org.id)
            await asyncio.to_thread(
                notify_admins_of_request,
                [(email, org.name) for email in emails],
                username,
                f"{base}{PAINEL_PATH}",
            )
    except Exception as exc:  # o pedido já está gravado; o aviso é best effort
        logger.warning("Aviso de pedido de exclusão não enviado: %s", exc)
    return _read(row)


async def get_my_deletion_request(db: AsyncSession, user_id: int) -> Optional[DeletionRequestRead]:
    row = (
        await db.execute(
            select(AccountDeletionRequest)
            .where(AccountDeletionRequest.user_id == user_id)
            .order_by(AccountDeletionRequest.id.desc())  # type: ignore[attr-defined]
        )
    ).scalars().first()
    return _read(row) if row else None


async def cancel_deletion(db: AsyncSession, user_id: int) -> DeletionRequestRead:
    row = await _pending(db, user_id)
    if not row:
        raise _error(409, versoes.DELETION_NOT_PENDING, "Não há pedido de exclusão pendente.")
    row.status = "canceled"
    row.canceled_at = _now()
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _read(row)


async def can_conclude(db: AsyncSession, actor_id: int, target_user_id: int) -> bool:
    if await is_user_superadmin(actor_id, db):
        return True
    if actor_id == target_user_id:
        return False
    org_ids = (
        await db.execute(select(UserOrganization.org_id).where(UserOrganization.user_id == target_user_id))
    ).scalars().all()
    if len(set(org_ids)) != 1:
        return False
    role_id = (
        await db.execute(
            select(UserOrganization.role_id).where(
                UserOrganization.user_id == actor_id, UserOrganization.org_id == org_ids[0]
            )
        )
    ).scalars().first()
    return role_id == ADMIN_ROLE_ID


async def list_deletion_requests(
    db: AsyncSession, actor_id: int, org_id: int, status: str, page: int = 1, per_page: int = 20
) -> list[AdminDeletionRequestRead]:
    is_admin = (
        await db.execute(
            select(func.count())
            .select_from(UserOrganization)
            .where(
                UserOrganization.user_id == actor_id,
                UserOrganization.org_id == org_id,
                UserOrganization.role_id == ADMIN_ROLE_ID,
            )
        )
    ).scalar_one() > 0
    if not is_admin and not await is_user_superadmin(actor_id, db):
        raise _error(403, versoes.DELETION_FORBIDDEN, "Apenas administradores da organização podem ver estes pedidos.")

    page = max(page, 1)
    rows = (
        await db.execute(
            select(AccountDeletionRequest, User)
            .join(User, User.id == AccountDeletionRequest.user_id)
            .join(UserOrganization, UserOrganization.user_id == User.id)
            .where(UserOrganization.org_id == org_id, AccountDeletionRequest.status == status)
            .order_by(AccountDeletionRequest.id.desc())  # type: ignore[attr-defined]
            .offset((page - 1) * per_page)
            .limit(per_page)
        )
    ).all()
    out = []
    for req, user in rows:
        base = _read(req)
        out.append(
            AdminDeletionRequestRead(
                **base.model_dump(),
                user_uuid=user.user_uuid,
                username=user.username,
                display_name=" ".join(p for p in (user.first_name, user.last_name) if p) or user.username,
                email=user.email,
                can_conclude=await can_conclude(db, actor_id, user.id),
            )
        )
    return out


def notify_admins_of_request(admins: list[tuple[str, str]], username: str, painel_url: str) -> None:
    """Um e-mail por administrador. ``admins``: (e-mail, nome da organização).

    Síncrono; quem chama roda numa thread. Falha de um envio não derruba os outros.
    """
    from src.services.email.utils import send_email

    for email, org_name in admins:
        corpo = (
            f"<p>Há um novo pedido de exclusão de conta de <strong>{html.escape(username)}</strong>"
            f" na organização {html.escape(org_name)}.</p>"
            f"<p>Para analisar e concluir, acesse o painel: "
            f"<a href=\"{html.escape(painel_url, quote=True)}\">{html.escape(painel_url)}</a></p>"
            "<p style=\"color:#666;font-size:12px\">A exclusão completa é irreversível e só é feita"
            " depois da sua confirmação.</p>"
        )
        try:
            send_email(to=email, subject="Pedido de exclusão de conta no Discipulei", body=corpo)
        except Exception as exc:  # provedor externo
            logger.warning("Aviso de exclusão não enviado: %s", exc)
