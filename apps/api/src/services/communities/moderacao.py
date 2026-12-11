"""Denunciar, fila de moderação, ocultação automática e filtro de termos
(requisito das lojas: Apple 1.2 e política de UGC do Google Play).

Regras, todas checadas aqui no servidor:

- **Denunciar** post, comentário ou perfil: uma denúncia por pessoa por item
  (repetir não muda nada e responde igual). Só denuncia o que consegue ler;
  ninguém denuncia o próprio conteúdo.
- **Sigilo**: quem denunciou nunca sai em resposta nenhuma — nem para o
  denunciado, nem para a Equipe (a fila mostra contagem, motivos e o texto
  livre, sem identificação).
- **Fila** só para admins, mantenedores e o grupo de moderadores que o admin
  escolhe no painel (N53). O grupo de autores do blog não modera por isso.
  Quem modera e não é admin só vê casos de espaços que ele mesmo pode ler
  (os espaços fechados por grupo continuam fechados).
- **Ocultar** nunca apaga: o item ganha ``moderation_state`` e some para
  todos, menos o autor (que vê o aviso) e a Equipe. "Descartar" e
  "Reexibir" limpam o campo. Toda decisão grava quem decidiu e quando.
- **Ocultação automática**: com N denúncias de pessoas distintas (padrão 3,
  configurável pelo admin; 0 desliga) o item sai do ar até a revisão.
- **Filtro de termos**: post ou comentário com termo da lista vai para
  revisão (fica oculto até a Equipe aprovar) em vez de ser recusado.

Ajustes da N53 (11/12/2026):

- **A2** casos graves (menores, risco de se machucar, ameaça) no topo da
  fila, com meta de 24 h; os demais, 72 h. A fila mostra o prazo.
- **A4** denúncia de conta com menos de 24 h não conta para a ocultação
  automática; e um item que a Equipe **manteve** (descartou ou reexibiu) só
  volta para a fila com denúncias novas, sem sair do ar.
- **A6** (mínimo) admin ou moderador avisa a pessoa (notificação sem dizer
  quem moderou) ou a remove da comunidade. Ninguém sanciona admin, a si
  mesmo ou, sem ser admin, outro moderador. Suspensão com prazo: depois.
- **A7** toda decisão fica registrada (quem, o quê e quando). Nos casos
  graves, o conteúdo é copiado na primeira denúncia grave e o caso não some
  quando o autor edita ou apaga o item. Prazo de guarda: decisão do dono.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from datetime import datetime, timedelta
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple, Union
from uuid import uuid4

from fastapi import HTTPException, Request
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.db.communities.communities import Community
from src.db.communities.discussion_comments import DiscussionComment
from src.db.communities.discussions import DISCUSSION_VISIBILITY_PUBLIC, Discussion
from src.db.communities.membros import CommunityOrgSettings
from src.db.communities.moderacao import (
    ACTION_AUTO_HIDE,
    ACTION_DISMISS,
    ACTION_FILTER,
    ACTION_HIDE,
    ACTION_REMOVE_MEMBER,
    ACTION_RESTORE,
    ACTION_WARN,
    AUTO_HIDE_THRESHOLD_MAX,
    CASE_DISMISSED,
    CASE_HIDDEN,
    CASE_OPEN,
    CASE_STATUSES,
    CONTACT_EMAIL_MAX,
    DEFAULT_AUTO_HIDE_THRESHOLD,
    FILTER_TERM_MAX_LEN,
    FILTER_TERMS_MAX,
    MOD_STATE_AUTO_HIDDEN,
    MOD_STATE_HIDDEN,
    MOD_STATE_REVIEW,
    MODERATOR_ACTIONS,
    NEW_ACCOUNT_HOURS,
    PERSON_ACTIONS,
    PERSON_WARN,
    REPORT_CLOSED,
    REPORT_DETAILS_MAX,
    REPORT_OPEN,
    REPORT_REASONS,
    REVIEW_HOURS_DEFAULT,
    REVIEW_HOURS_SEVERE,
    SEVERE_REASONS,
    TARGET_COMMENT,
    TARGET_DISCUSSION,
    TARGET_PROFILE,
    TARGET_TYPES,
    ContentReport,
    ModerationAction,
    ModerationCase,
    ModerationCaseList,
    ModerationCaseRead,
    ModerationContactRead,
    ModerationSettingsRead,
    ModerationSettingsUpdate,
    ModeratorsGroupRef,
    PersonRef,
    ReportCreate,
    ReportReceived,
)
from src.db.communities.social import NOTIFICATION_MODERATION_WARNING, CommunityNotification, CommunityProfile
from src.db.organizations import Organization
from src.db.user_organizations import UserOrganization
from src.db.usergroup_user import UserGroupUser
from src.db.usergroups import UserGroup
from src.db.users import AnonymousUser, APITokenUser, PublicUser, User
from src.services.communities.bloqueios import has_blocked
from src.services.communities.moderation import parse_content_for_moderation
from src.services.communities.visibility import is_private, privacy_viewer_id

logger = logging.getLogger(__name__)

CurrentUser = Union[PublicUser, AnonymousUser, APITokenUser]

QUEUE_PAGE_MAX = 50
QUEUE_SCAN_MAX = 500
EXCERPT_CHARS = 280
DETAILS_IN_QUEUE = 10

_EMAIL_RE = re.compile(r"^[^@\s<>\"',;]+@[^@\s<>\"',;]+\.[^@\s<>\"',;]+$")


def _now() -> str:
    return str(datetime.now())


def _when(text: Optional[str]) -> Optional[datetime]:
    """Data gravada como texto (``str(datetime.now())`` ou ISO) -> datetime
    local sem fuso, para comparar com ``datetime.now()``."""
    if not text:
        return None
    try:
        d = datetime.fromisoformat(str(text).strip())
    except ValueError:
        return None
    return d.astimezone().replace(tzinfo=None) if d.tzinfo else d


# ---------------------------------------------------------------------------
# Quem modera
# ---------------------------------------------------------------------------


async def _is_admin(db: AsyncSession, user_id: int, org_id: int) -> bool:
    from src.security.org_auth import is_org_admin

    return bool(user_id) and await is_org_admin(user_id, org_id, db)


async def is_moderator(db: AsyncSession, user_id: int, org_id: int) -> bool:
    """Admins, mantenedores e quem está no grupo de moderadores da org (N53).
    Estar no grupo de autores do blog não basta."""
    if not user_id:
        return False
    if await _is_admin(db, user_id, org_id):
        return True
    row = await _settings_row(db, org_id)
    if not row or not row.moderators_usergroup_id:
        return False
    found = (await db.execute(
        select(UserGroupUser.id).where(
            UserGroupUser.usergroup_id == row.moderators_usergroup_id,
            UserGroupUser.user_id == user_id,
        )
    )).first()
    return found is not None


async def _require_member(db: AsyncSession, current_user: CurrentUser, org_id: int) -> int:
    from src.services.communities.social import _require_member as require

    return await require(db, current_user, org_id)


async def ensure_moderator(db: AsyncSession, current_user: CurrentUser, org_id: int) -> int:
    viewer_id = await _require_member(db, current_user, org_id)
    if not await is_moderator(db, viewer_id, org_id):
        raise HTTPException(status_code=403, detail="Only the moderation team can see this")
    return viewer_id


async def _require_admin(db: AsyncSession, current_user: CurrentUser, org_id: int) -> int:
    viewer_id = await _require_member(db, current_user, org_id)
    if not await _is_admin(db, viewer_id, org_id):
        raise HTTPException(status_code=403, detail="Only admins can do this")
    return viewer_id


# ---------------------------------------------------------------------------
# Leitura de itens moderados ou de quem a pessoa bloqueou
# ---------------------------------------------------------------------------


async def ensure_discussion_reachable(db: AsyncSession, discussion: Discussion, current_user: CurrentUser) -> None:
    """404 (igual a "não existe") para post de quem a pessoa bloqueou e para
    post fora do ar, a menos que seja o autor ou alguém da Equipe."""
    viewer_id = privacy_viewer_id(current_user)
    if viewer_id and discussion.author_id == viewer_id:
        return
    if viewer_id and await has_blocked(db, viewer_id, discussion.author_id, discussion.org_id):
        raise HTTPException(status_code=404, detail="Discussion not found")
    if discussion.moderation_state:
        if not viewer_id or not await is_moderator(db, viewer_id, discussion.org_id):
            raise HTTPException(status_code=404, detail="Discussion not found")


# ---------------------------------------------------------------------------
# Configuração (admin) e contato publicado
# ---------------------------------------------------------------------------


async def _settings_row(db: AsyncSession, org_id: int) -> Optional[CommunityOrgSettings]:
    return (await db.execute(
        select(CommunityOrgSettings).where(CommunityOrgSettings.org_id == org_id)
    )).scalars().first()


def _threshold(row: Optional[CommunityOrgSettings]) -> int:
    if row is None or row.report_auto_hide_threshold is None:
        return DEFAULT_AUTO_HIDE_THRESHOLD
    return max(0, int(row.report_auto_hide_threshold))


def _terms(row: Optional[CommunityOrgSettings]) -> List[str]:
    raw = (row.moderation_filter_terms if row else None) or []
    return [str(t) for t in raw if isinstance(t, str) and t.strip()]


async def _settings_read(db: AsyncSession, row: Optional[CommunityOrgSettings]) -> ModerationSettingsRead:
    group = None
    if row is not None and row.moderators_usergroup_id:
        g = (await db.execute(
            select(UserGroup).where(UserGroup.id == row.moderators_usergroup_id)
        )).scalars().first()
        if g is not None:
            group = ModeratorsGroupRef(usergroup_uuid=g.usergroup_uuid, name=g.name)
    return ModerationSettingsRead(
        contact_email=(row.moderation_contact_email if row else "") or "",
        auto_hide_threshold=_threshold(row),
        filter_terms=_terms(row),
        moderators_usergroup=group,
    )


async def get_settings(db: AsyncSession, current_user: CurrentUser, org_id: int) -> ModerationSettingsRead:
    await _require_admin(db, current_user, org_id)
    return await _settings_read(db, await _settings_row(db, org_id))


def _clean_terms(terms: Sequence[str]) -> List[str]:
    out: List[str] = []
    seen: Set[str] = set()
    for raw in terms:
        if not isinstance(raw, str):
            raise HTTPException(status_code=422, detail="Filter terms must be text")
        term = " ".join(raw.split())
        if not term:
            continue
        if len(term) > FILTER_TERM_MAX_LEN:
            raise HTTPException(
                status_code=422, detail=f"Each filter term must have at most {FILTER_TERM_MAX_LEN} characters"
            )
        key = normalize_text(term)
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(term)
    if len(out) > FILTER_TERMS_MAX:
        raise HTTPException(status_code=422, detail=f"At most {FILTER_TERMS_MAX} filter terms")
    return out


def _clean_email(value: str) -> str:
    email = (value or "").strip()
    if not email:
        return ""
    if len(email) > CONTACT_EMAIL_MAX or not _EMAIL_RE.match(email):
        raise HTTPException(status_code=422, detail="Enter a valid contact e-mail")
    return email


async def update_settings(
    db: AsyncSession, current_user: CurrentUser, org_id: int, data: ModerationSettingsUpdate
) -> ModerationSettingsRead:
    await _require_admin(db, current_user, org_id)
    row = await _settings_row(db, org_id)
    if row is None:
        row = CommunityOrgSettings(org_id=org_id, creation_date=_now(), update_date=_now())
    if data.contact_email is not None:
        row.moderation_contact_email = _clean_email(data.contact_email)
    if data.auto_hide_threshold is not None:
        value = int(data.auto_hide_threshold)
        if value < 0 or value > AUTO_HIDE_THRESHOLD_MAX:
            raise HTTPException(
                status_code=422, detail=f"The report limit must be between 0 and {AUTO_HIDE_THRESHOLD_MAX}"
            )
        row.report_auto_hide_threshold = value
    if data.filter_terms is not None:
        row.moderation_filter_terms = _clean_terms(data.filter_terms)
    if data.moderators_usergroup_uuid is not None:
        group_uuid = data.moderators_usergroup_uuid.strip()
        if not group_uuid:
            row.moderators_usergroup_id = None
        else:
            g = (await db.execute(
                select(UserGroup).where(UserGroup.usergroup_uuid == group_uuid, UserGroup.org_id == org_id)
            )).scalars().first()
            if g is None:
                raise HTTPException(status_code=422, detail="Choose a user group of this organization")
            row.moderators_usergroup_id = g.id
    row.update_date = _now()
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return await _settings_read(db, row)


async def get_contact(db: AsyncSession, org_id: int) -> ModerationContactRead:
    """Contato publicado da moderação. Público: é o canal que as lojas exigem."""
    org = (await db.execute(select(Organization.id).where(Organization.id == org_id))).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
    row = await _settings_row(db, org_id)
    email = (row.moderation_contact_email if row else "") or ""
    return ModerationContactRead(email=email or None)


# ---------------------------------------------------------------------------
# Filtro de termos
# ---------------------------------------------------------------------------


def normalize_text(text: str) -> str:
    """Minúsculas, sem acentos e com espaços simples (para comparar termos)."""
    decomposed = unicodedata.normalize("NFKD", text or "")
    plain = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(plain.lower().split())


def find_term(texts: Iterable[Optional[str]], terms: Sequence[str]) -> Optional[str]:
    """Primeiro termo da lista que aparece como palavra (ou expressão) inteira."""
    if not terms:
        return None
    hay = normalize_text(" ".join(parse_content_for_moderation(t or "") for t in texts))
    if not hay:
        return None
    for term in terms:
        needle = normalize_text(term)
        if needle and re.search(rf"(?<!\w){re.escape(needle)}(?!\w)", hay):
            return term
    return None


async def screen_content(
    db: AsyncSession,
    *,
    org_id: int,
    target_type: str,
    item,
    author_id: int,
    texts: Sequence[Optional[str]],
) -> Optional[str]:
    """Antes do commit de quem chamou: se o texto tiver termo da lista, o item
    vai para revisão (``moderation_state='review'``) e entra na fila. Devolve
    o termo encontrado (ou None)."""
    term = find_term(texts, _terms(await _settings_row(db, org_id)))
    if not term:
        return None
    if item.moderation_state not in (MOD_STATE_HIDDEN, MOD_STATE_AUTO_HIDDEN):
        item.moderation_state = MOD_STATE_REVIEW
    db.add(item)
    await db.flush()
    case = await _case_for(db, org_id, target_type, item.id, author_id)
    case.flagged_by_filter = True
    case.filter_term = term[:FILTER_TERM_MAX_LEN]
    if case.status != CASE_HIDDEN:
        case.status = CASE_OPEN
    case.update_date = _now()
    db.add(case)
    await db.flush()
    _log(db, case, ACTION_FILTER)
    return term


async def screen_discussion(db: AsyncSession, discussion: Discussion) -> Optional[str]:
    if is_private(discussion):
        return None
    return await screen_content(
        db, org_id=discussion.org_id, target_type=TARGET_DISCUSSION, item=discussion,
        author_id=discussion.author_id, texts=[discussion.title, discussion.content],
    )


async def screen_comment(db: AsyncSession, comment: DiscussionComment, discussion: Discussion) -> Optional[str]:
    return await screen_content(
        db, org_id=discussion.org_id, target_type=TARGET_COMMENT, item=comment,
        author_id=comment.author_id, texts=[comment.content],
    )


# ---------------------------------------------------------------------------
# Casos e estado dos itens
# ---------------------------------------------------------------------------


async def _case_for(
    db: AsyncSession, org_id: int, target_type: str, target_id: int, target_user_id: Optional[int]
) -> ModerationCase:
    case = (await db.execute(
        select(ModerationCase).where(
            ModerationCase.target_type == target_type, ModerationCase.target_id == target_id
        )
    )).scalars().first()
    if case is None:
        case = ModerationCase(
            case_uuid=f"modcase_{uuid4()}",
            org_id=org_id,
            target_type=target_type,
            target_id=target_id,
            target_user_id=target_user_id,
            status=CASE_OPEN,
            creation_date=_now(),
            update_date=_now(),
        )
        db.add(case)
        await db.flush()
    return case


def _log(db: AsyncSession, case: ModerationCase, action: str, actor_id: Optional[int] = None) -> None:
    db.add(ModerationAction(case_id=case.id, actor_id=actor_id, action=action, creation_date=_now()))


async def _load_item(db: AsyncSession, case: ModerationCase):
    if case.target_type == TARGET_DISCUSSION:
        return (await db.execute(select(Discussion).where(Discussion.id == case.target_id))).scalars().first()
    if case.target_type == TARGET_COMMENT:
        return (await db.execute(
            select(DiscussionComment).where(DiscussionComment.id == case.target_id)
        )).scalars().first()
    return (await db.execute(
        select(CommunityProfile).where(
            CommunityProfile.user_id == case.target_id, CommunityProfile.org_id == case.org_id
        )
    )).scalars().first()


async def _set_item_state(db: AsyncSession, case: ModerationCase, state: Optional[str]) -> bool:
    item = await _load_item(db, case)
    if item is None and case.target_type == TARGET_PROFILE and state is not None:
        # Sem linha de perfil ainda: cria desligada, já marcada.
        item = CommunityProfile(
            user_id=case.target_id, org_id=case.org_id, visible=False, bio="",
            creation_date=_now(), update_date=_now(),
        )
    if item is None:
        return False
    item.moderation_state = state
    db.add(item)
    return True


async def forget_item(db: AsyncSession, target_type: str, target_id: int) -> None:
    """Item apagado: o caso (e as denúncias, em cascata) vai junto. Sem commit.

    Caso grave com evidência retida (A7) fica: só registra quando o item foi
    apagado."""
    case = (await db.execute(
        select(ModerationCase).where(
            ModerationCase.target_type == target_type, ModerationCase.target_id == target_id
        )
    )).scalars().first()
    if case is None:
        return
    if case.evidence is not None:
        case.evidence = {**case.evidence, "item_deleted_at": _now()}
        case.update_date = _now()
        db.add(case)
        return
    await db.delete(case)


async def _snapshot(db: AsyncSession, case: ModerationCase) -> Dict[str, Any]:
    """Cópia do conteúdo como está agora (evidência dos casos graves)."""
    item = await _load_item(db, case)
    snap: Dict[str, Any] = {"captured_at": _now(), "target_type": case.target_type, "title": "", "content": ""}
    if case.target_type == TARGET_DISCUSSION and item is not None:
        snap.update(title=item.title or "", content=item.content or "", discussion_uuid=item.discussion_uuid)
    elif case.target_type == TARGET_COMMENT and item is not None:
        snap.update(content=item.content or "", comment_uuid=item.comment_uuid)
    elif case.target_type == TARGET_PROFILE:
        snap.update(content=(item.bio if item is not None else "") or "")
    author = (await db.execute(select(User).where(User.id == case.target_user_id))).scalars().first() \
        if case.target_user_id else None
    if author is not None:
        snap.update(
            author_user_uuid=author.user_uuid,
            author_username=author.username,
            author_name=f"{author.first_name or ''} {author.last_name or ''}".strip(),
        )
        if case.target_type == TARGET_PROFILE:
            snap["title"] = snap["author_name"] or author.username
    snap["reports"] = []
    return snap


async def _retain_evidence(
    db: AsyncSession, case: ModerationCase, reason: str, details: str, when: str
) -> None:
    """A7: a primeira denúncia grave copia o conteúdo; daí em diante cada
    denúncia do caso entra na cópia (sem quem denunciou). Sem commit."""
    if case.evidence is None:
        if reason not in SEVERE_REASONS:
            return
        evidence = await _snapshot(db, case)
    else:
        evidence = dict(case.evidence)
    reports = list(evidence.get("reports") or [])
    reports.append({"reason": reason, "details": details, "creation_date": when})
    # Atribuição nova (não mutação), para o JSON ser gravado.
    case.evidence = {**evidence, "reports": reports}


# ---------------------------------------------------------------------------
# Denunciar
# ---------------------------------------------------------------------------


async def _resolve_target(
    request: Request, db: AsyncSession, current_user: CurrentUser, org_id: int, viewer_id: int,
    target_type: str, target_uuid: str,
) -> Tuple[int, int]:
    """(id do item, id do autor), se a pessoa puder ler o item."""
    from src.security.rbac import AccessAction, check_resource_access

    not_found = HTTPException(status_code=404, detail="Content not found")

    async def readable_discussion(d: Optional[Discussion]) -> Discussion:
        if d is None or d.org_id != org_id or is_private(d):
            raise not_found
        await ensure_discussion_reachable(db, d, current_user)
        community = (await db.execute(select(Community).where(Community.id == d.community_id))).scalars().first()
        if community is None:
            raise not_found
        await check_resource_access(request, db, current_user, community.community_uuid, AccessAction.READ)
        return d

    if target_type == TARGET_DISCUSSION:
        d = (await db.execute(select(Discussion).where(Discussion.discussion_uuid == target_uuid))).scalars().first()
        d = await readable_discussion(d)
        return d.id, d.author_id
    if target_type == TARGET_COMMENT:
        c = (await db.execute(
            select(DiscussionComment).where(DiscussionComment.comment_uuid == target_uuid)
        )).scalars().first()
        if c is None:
            raise not_found
        d = (await db.execute(select(Discussion).where(Discussion.id == c.discussion_id))).scalars().first()
        await readable_discussion(d)
        if c.moderation_state and c.author_id != viewer_id:
            raise not_found
        return c.id, c.author_id
    # Perfil: a pessoa precisa estar visível para quem denuncia (página Pessoas).
    from src.services.communities.social import _person_or_404

    user, _profile = await _person_or_404(db, org_id, viewer_id, target_uuid)
    return user.id, user.id


async def create_report(
    request: Request, db: AsyncSession, current_user: CurrentUser, org_id: int, data: ReportCreate
) -> ReportReceived:
    from src.services.communities.social import _throttle_or_429

    viewer_id = await _require_member(db, current_user, org_id)
    if data.target_type not in TARGET_TYPES:
        raise HTTPException(status_code=422, detail=f"target_type must be one of: {', '.join(TARGET_TYPES)}")
    if data.reason not in REPORT_REASONS:
        raise HTTPException(status_code=422, detail=f"reason must be one of: {', '.join(REPORT_REASONS)}")
    details = " ".join((data.details or "").split())
    if len(details) > REPORT_DETAILS_MAX:
        raise HTTPException(status_code=422, detail=f"Details must have at most {REPORT_DETAILS_MAX} characters")
    target_uuid = (data.target_uuid or "").strip()[:120]
    if not target_uuid:
        raise HTTPException(status_code=422, detail="target_uuid is required")
    _throttle_or_429(f"social_report:{viewer_id}", 20, 600)

    target_id, target_user_id = await _resolve_target(
        request, db, current_user, org_id, viewer_id, data.target_type, target_uuid
    )
    if target_user_id == viewer_id:
        raise HTTPException(status_code=422, detail="You cannot report your own content")

    for attempt in range(2):
        try:
            await _register_report(db, org_id, viewer_id, data.target_type, target_id, target_user_id, data.reason, details)
            break
        except IntegrityError:
            # Duas abas ao mesmo tempo: a outra já gravou (denúncia ou caso).
            await db.rollback()
            if attempt == 1:
                logger.warning("Denúncia não registrada após conflito")
    return ReportReceived()


async def _established_reports(db: AsyncSession, case_id: int) -> int:
    """Denúncias pendentes de contas com pelo menos 24 h (A4). Conta com data
    ilegível conta (como antes)."""
    limit = datetime.now() - timedelta(hours=NEW_ACCOUNT_HOURS)
    created = (await db.execute(
        select(User.creation_date)
        .join(ContentReport, ContentReport.reporter_id == User.id)
        .where(ContentReport.case_id == case_id, ContentReport.status == REPORT_OPEN)
    )).scalars().all()
    total = 0
    for text in created:
        when = _when(text)
        if when is None or when <= limit:
            total += 1
    return total


async def _register_report(
    db: AsyncSession, org_id: int, reporter_id: int, target_type: str, target_id: int,
    target_user_id: int, reason: str, details: str,
) -> None:
    existing = (await db.execute(
        select(ContentReport.id).where(
            ContentReport.reporter_id == reporter_id,
            ContentReport.target_type == target_type,
            ContentReport.target_id == target_id,
        )
    )).first()
    if existing:
        return  # idempotente: a primeira denúncia vale

    case = await _case_for(db, org_id, target_type, target_id, target_user_id)
    if case.status == CASE_DISMISSED:
        # Denúncia nova depois de uma decisão reabre o caso, contando do zero.
        case.status = CASE_OPEN
        case.auto_hidden = False
        case.flagged_by_filter = False
    now = _now()
    db.add(ContentReport(
        report_uuid=f"report_{uuid4()}",
        org_id=org_id,
        case_id=case.id,
        reporter_id=reporter_id,
        target_type=target_type,
        target_id=target_id,
        reason=reason,
        details=details,
        status=REPORT_OPEN,
        creation_date=now,
    ))
    await db.flush()
    await _retain_evidence(db, case, reason, details, now)

    # A4: item que a Equipe manteve não sai do ar sozinho de novo.
    kept = case.decision in (ACTION_DISMISS, ACTION_RESTORE)
    if case.status == CASE_OPEN and not kept:
        threshold = _threshold(await _settings_row(db, org_id))
        if threshold > 0 and await _established_reports(db, case.id) >= threshold:
            item = await _load_item(db, case)
            if item is not None and not item.moderation_state:
                item.moderation_state = MOD_STATE_AUTO_HIDDEN
                db.add(item)
                case.auto_hidden = True
                _log(db, case, ACTION_AUTO_HIDE)
            elif item is None and case.target_type == TARGET_PROFILE:
                await _set_item_state(db, case, MOD_STATE_AUTO_HIDDEN)
                case.auto_hidden = True
                _log(db, case, ACTION_AUTO_HIDE)
    case.update_date = _now()
    db.add(case)
    await db.commit()


# ---------------------------------------------------------------------------
# Fila
# ---------------------------------------------------------------------------


def _person_ref(u: Optional[User]) -> Optional[PersonRef]:
    if u is None:
        return None
    return PersonRef(
        user_uuid=u.user_uuid, username=u.username, first_name=u.first_name or "",
        last_name=u.last_name or "", avatar_image=u.avatar_image or "",
    )


def _excerpt(content: Optional[str]) -> str:
    text = " ".join(parse_content_for_moderation(content or "").split())
    if len(text) <= EXCERPT_CHARS:
        return text
    return text[:EXCERPT_CHARS].rstrip() + "…"


async def _build_reads(db: AsyncSession, cases: Sequence[ModerationCase]) -> List[Tuple[ModerationCase, ModerationCaseRead, Optional[int]]]:
    """Monta a prévia de cada caso. Devolve (caso, leitura, id do espaço)."""
    if not cases:
        return []
    disc_ids = {c.target_id for c in cases if c.target_type == TARGET_DISCUSSION}
    comment_ids = {c.target_id for c in cases if c.target_type == TARGET_COMMENT}
    profile_ids = {c.target_id for c in cases if c.target_type == TARGET_PROFILE}
    org_ids = {c.org_id for c in cases}

    comments: Dict[int, DiscussionComment] = {}
    if comment_ids:
        comments = {
            c.id: c for c in (await db.execute(
                select(DiscussionComment).where(DiscussionComment.id.in_(comment_ids))  # type: ignore[attr-defined]
            )).scalars().all()
        }
    all_disc_ids = disc_ids | {c.discussion_id for c in comments.values()}
    discussions: Dict[int, Tuple[Discussion, Community]] = {}
    if all_disc_ids:
        for d, community in (await db.execute(
            select(Discussion, Community)
            .join(Community, Community.id == Discussion.community_id)
            .where(Discussion.id.in_(all_disc_ids))  # type: ignore[attr-defined]
        )).all():
            discussions[d.id] = (d, community)
    profiles: Dict[int, CommunityProfile] = {}
    if profile_ids:
        profiles = {
            p.user_id: p for p in (await db.execute(
                select(CommunityProfile).where(
                    CommunityProfile.user_id.in_(profile_ids),  # type: ignore[attr-defined]
                    CommunityProfile.org_id.in_(org_ids),  # type: ignore[attr-defined]
                )
            )).scalars().all()
        }
    user_ids = {c.target_user_id for c in cases if c.target_user_id} | {c.decided_by for c in cases if c.decided_by}
    users: Dict[int, User] = {}
    if user_ids:
        users = {
            u.id: u for u in (await db.execute(select(User).where(User.id.in_(user_ids)))).scalars().all()  # type: ignore[attr-defined]
        }
    reports: Dict[int, List[Tuple[str, str, str, str]]] = {}
    for case_id, reason, details, status, created in (await db.execute(
        select(
            ContentReport.case_id, ContentReport.reason, ContentReport.details,
            ContentReport.status, ContentReport.creation_date,
        )
        .where(ContentReport.case_id.in_([c.id for c in cases]))  # type: ignore[attr-defined]
        .order_by(ContentReport.creation_date.desc())  # type: ignore[union-attr]
    )).all():
        reports.setdefault(case_id, []).append((reason, details, status, created))

    out = []
    for case in cases:
        rows = reports.get(case.id, [])
        pending = [r for r in rows if r[2] == REPORT_OPEN]
        basis = pending or rows
        reasons: Dict[str, int] = {}
        for reason, _details, _status, _created in basis:
            reasons[reason] = reasons.get(reason, 0) + 1
        severe = any(r[0] in SEVERE_REASONS for r in basis)
        due_at: Optional[str] = None
        overdue = False
        if case.status == CASE_OPEN:
            # Meta de análise (A2) conta da denúncia pendente mais antiga
            # (ou de quando o filtro de termos reteve o item).
            starts = [w for w in (_when(r[3]) for r in pending) if w is not None]
            start = min(starts) if starts else _when(case.update_date or case.creation_date)
            if start is not None:
                due = start + timedelta(hours=REVIEW_HOURS_SEVERE if severe else REVIEW_HOURS_DEFAULT)
                due_at = due.isoformat()
                overdue = datetime.now() > due
        read = ModerationCaseRead(
            case_uuid=case.case_uuid,
            target_type=case.target_type,
            status=case.status,
            flagged_by_filter=case.flagged_by_filter,
            filter_term=case.filter_term or "",
            auto_hidden=case.auto_hidden,
            pending_reports=len(pending),
            total_reports=len(rows),
            reasons=reasons,
            details=[r[1] for r in basis if r[1]][:DETAILS_IN_QUEUE],
            author=_person_ref(users.get(case.target_user_id or 0)),
            decision=case.decision,
            decided_by=_person_ref(users.get(case.decided_by or 0)),
            decided_at=case.decided_at,
            severe=severe,
            due_at=due_at,
            overdue=overdue,
            evidence_retained=case.evidence is not None,
            creation_date=case.creation_date,
            update_date=case.update_date,
        )
        community_id: Optional[int] = None
        if case.target_type == TARGET_DISCUSSION:
            pair = discussions.get(case.target_id)
            if pair is None or is_private(pair[0]):
                read.item_missing = True
            else:
                d, community = pair
                read.content_state = d.moderation_state
                read.title = d.title
                read.excerpt = _excerpt(d.content)
                read.discussion_uuid = d.discussion_uuid
                read.community_uuid = community.community_uuid
                read.community_name = community.name
                community_id = community.id
        elif case.target_type == TARGET_COMMENT:
            c = comments.get(case.target_id)
            pair = discussions.get(c.discussion_id) if c else None
            if c is None or pair is None or is_private(pair[0]):
                read.item_missing = True
            else:
                d, community = pair
                read.content_state = c.moderation_state
                read.title = d.title
                read.excerpt = _excerpt(c.content)
                read.discussion_uuid = d.discussion_uuid
                read.comment_uuid = c.comment_uuid
                read.community_uuid = community.community_uuid
                read.community_name = community.name
                community_id = community.id
        else:
            u = users.get(case.target_id)
            p = profiles.get(case.target_id)
            if u is None:
                read.item_missing = True
            else:
                read.content_state = p.moderation_state if p else None
                read.title = f"{u.first_name or ''} {u.last_name or ''}".strip() or u.username
                read.excerpt = (p.bio if p else "") or ""
        out.append((case, read, community_id))
    return out


async def _visible_case_reads(
    request: Request, db: AsyncSession, current_user: CurrentUser, org_id: int, viewer_id: int,
    statuses: Sequence[str], case_uuid: Optional[str] = None,
) -> List[Tuple[ModerationCase, ModerationCaseRead]]:
    stmt = select(ModerationCase).where(
        ModerationCase.org_id == org_id,
        ModerationCase.status.in_(list(statuses)),  # type: ignore[attr-defined]
    )
    if case_uuid:
        stmt = stmt.where(ModerationCase.case_uuid == case_uuid)
    cases = list((await db.execute(
        stmt.order_by(ModerationCase.update_date.desc()).limit(QUEUE_SCAN_MAX)  # type: ignore[union-attr]
    )).scalars().all())
    built = [b for b in await _build_reads(db, cases) if not b[1].item_missing]
    if not built or await _is_admin(db, viewer_id, org_id):
        return [(c, r) for c, r, _ in built]

    # Equipe sem ser admin: só espaços que ela mesma lê e só pessoas que ela vê
    # (os espaços e grupos restritos continuam fechados).
    from src.security.rbac import readable_communities_clause
    from src.services.communities.social import _get_org, _visibility_for

    org = await _get_org(db, org_id)
    clause = await readable_communities_clause(request, db, current_user, org, is_member=True)
    readable = set((await db.execute(
        select(Community.id).where(Community.org_id == org_id, clause)
    )).scalars().all())
    people = [c.target_id for c, _r, _cid in built if c.target_type == TARGET_PROFILE]
    vis = await _visibility_for(db, org_id, viewer_id, people) if people else None
    out = []
    for case, read, community_id in built:
        if case.target_type == TARGET_PROFILE:
            if vis is not None and vis.can_see(case.target_id):
                out.append((case, read))
        elif community_id in readable:
            out.append((case, read))
    return out


async def list_cases(
    request: Request, db: AsyncSession, current_user: CurrentUser, org_id: int,
    status: str = CASE_OPEN, page: int = 1, limit: int = 20,
) -> ModerationCaseList:
    viewer_id = await ensure_moderator(db, current_user, org_id)
    if status not in CASE_STATUSES:
        raise HTTPException(status_code=422, detail=f"status must be one of: {', '.join(CASE_STATUSES)}")
    page = max(1, page)
    limit = max(1, min(limit, QUEUE_PAGE_MAX))
    visible = await _visible_case_reads(request, db, current_user, org_id, viewer_id, [status])
    if status == CASE_OPEN:
        # A2: graves primeiro; depois, o prazo que vence antes.
        visible.sort(key=lambda cr: (not cr[1].severe, _when(cr[1].due_at) or datetime.max))
        open_count = len(visible)
    else:
        open_count = len(await _visible_case_reads(request, db, current_user, org_id, viewer_id, [CASE_OPEN]))
    start = (page - 1) * limit
    return ModerationCaseList(
        cases=[r for _c, r in visible[start:start + limit]],
        total=len(visible),
        open_count=open_count,
    )


async def open_count(request: Request, db: AsyncSession, current_user: CurrentUser, org_id: int) -> int:
    viewer_id = await ensure_moderator(db, current_user, org_id)
    return len(await _visible_case_reads(request, db, current_user, org_id, viewer_id, [CASE_OPEN]))


async def act_on_case(
    request: Request, db: AsyncSession, current_user: CurrentUser, org_id: int, case_uuid: str, action: str
) -> ModerationCaseRead:
    """Ocultar (reversível), descartar ou reexibir. Grava quem e quando."""
    viewer_id = await ensure_moderator(db, current_user, org_id)
    if action not in MODERATOR_ACTIONS:
        raise HTTPException(status_code=422, detail=f"action must be one of: {', '.join(MODERATOR_ACTIONS)}")
    found = await _visible_case_reads(request, db, current_user, org_id, viewer_id, CASE_STATUSES, case_uuid)
    if not found:
        raise HTTPException(status_code=404, detail="Case not found")
    case, _read = found[0]

    if action == ACTION_HIDE:
        await _set_item_state(db, case, MOD_STATE_HIDDEN)
        case.status = CASE_HIDDEN
    else:
        await _set_item_state(db, case, None)
        case.status = CASE_DISMISSED
    for report in (await db.execute(
        select(ContentReport).where(ContentReport.case_id == case.id, ContentReport.status == REPORT_OPEN)
    )).scalars().all():
        report.status = REPORT_CLOSED
        db.add(report)
    now = _now()
    case.decision = action
    case.decided_by = viewer_id
    case.decided_at = now
    case.update_date = now
    db.add(case)
    _log(db, case, action, viewer_id)
    await db.commit()
    await db.refresh(case)
    built = await _build_reads(db, [case])
    return built[0][1]


# ---------------------------------------------------------------------------
# Sobre a pessoa (A6, mínimo): aviso e remoção da comunidade
# ---------------------------------------------------------------------------


async def _after_member_removed(db: AsyncSession, org_id: int, user_id: int) -> None:
    """Mesmos efeitos da remoção de membro do painel (``remove_user_from_org``):
    sessão, contagem de membros e webhook. Falha aqui nunca desfaz a remoção."""
    try:
        from src.routers.users import _invalidate_session_cache

        _invalidate_session_cache(user_id)
    except Exception as exc:
        logger.warning("Cache de sessão não invalidado: %s", exc)
    try:
        from src.security.features_utils.usage import decrease_feature_usage

        await decrease_feature_usage("members", org_id, db)
    except Exception as exc:
        logger.warning("Contagem de membros não atualizada: %s", exc)
    try:
        from src.services.webhooks.dispatch import dispatch_webhooks

        await dispatch_webhooks(
            event_name="user_removed_from_org", org_id=org_id, data={"user_id": user_id, "org_id": org_id}
        )
    except Exception as exc:
        logger.warning("Webhook de remoção não enviado: %s", exc)


async def act_on_person(
    request: Request, db: AsyncSession, current_user: CurrentUser, org_id: int, case_uuid: str, action: str
) -> ModerationCaseRead:
    """``warn``: aviso por notificação (sem dizer quem moderou nem quem
    denunciou). ``remove``: remove a pessoa da comunidade. As duas ficam no
    histórico (quem e quando). Ninguém age sobre admin nem sobre si mesmo;
    sobre outro moderador, só admin."""
    viewer_id = await ensure_moderator(db, current_user, org_id)
    if action not in PERSON_ACTIONS:
        raise HTTPException(status_code=422, detail=f"action must be one of: {', '.join(PERSON_ACTIONS)}")
    found = await _visible_case_reads(request, db, current_user, org_id, viewer_id, CASE_STATUSES, case_uuid)
    if not found:
        raise HTTPException(status_code=404, detail="Case not found")
    case, _read = found[0]
    target_id = case.target_user_id
    if not target_id:
        raise HTTPException(status_code=422, detail="This case has no person to act on")
    if target_id == viewer_id:
        raise HTTPException(status_code=422, detail="You cannot act on yourself")
    if await _is_admin(db, target_id, org_id):
        raise HTTPException(status_code=403, detail="Admins cannot be sanctioned here")
    if await is_moderator(db, target_id, org_id) and not await _is_admin(db, viewer_id, org_id):
        raise HTTPException(status_code=403, detail="Only admins can act on the moderation team")

    if action == PERSON_WARN:
        db.add(CommunityNotification(
            notification_uuid=f"notification_{uuid4()}",
            user_id=target_id,
            org_id=org_id,
            # A própria pessoa: a notificação nunca revela quem moderou.
            actor_id=target_id,
            kind=NOTIFICATION_MODERATION_WARNING,
            creation_date=_now(),
        ))
        _log(db, case, ACTION_WARN, viewer_id)
        await db.commit()
    else:
        membership = (await db.execute(
            select(UserOrganization).where(UserOrganization.user_id == target_id, UserOrganization.org_id == org_id)
        )).scalars().first()
        if membership is None:
            raise HTTPException(status_code=404, detail="This person is no longer a member")
        await db.delete(membership)
        _log(db, case, ACTION_REMOVE_MEMBER, viewer_id)
        await db.commit()
        # ``get_user_org`` guarda na sessão as memberships já vistas: sem isto,
        # o resto desta mesma sessão ainda trataria a pessoa como membro.
        cache = getattr(db, "_user_org_cache", None)
        if isinstance(cache, dict):
            cache.pop((target_id, org_id), None)
        await _after_member_removed(db, org_id, target_id)
    await db.refresh(case)
    return (await _build_reads(db, [case]))[0][1]


__all__ = [
    "ACTION_DISMISS",
    "ACTION_HIDE",
    "ACTION_RESTORE",
    "act_on_case",
    "act_on_person",
    "create_report",
    "ensure_discussion_reachable",
    "ensure_moderator",
    "find_term",
    "forget_item",
    "get_contact",
    "get_settings",
    "is_moderator",
    "list_cases",
    "normalize_text",
    "open_count",
    "screen_comment",
    "screen_discussion",
    "update_settings",
]
