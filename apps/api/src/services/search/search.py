from typing import Any, List, Sequence
from fastapi import Request
from sqlalchemy import ColumnElement, func, true as sa_true
from sqlmodel import select, or_, and_
from sqlmodel.ext.asyncio.session import AsyncSession
from pydantic import BaseModel, ConfigDict
from src.db.users import PublicUser, AnonymousUser, UserReadPublic, User, APITokenUser
from src.db.courses.courses import CourseRead
from src.db.folders.folders import Folder, FolderRead
from src.db.organizations import Organization
from src.db.user_organizations import UserOrganization
from src.db.communities.communities import Community, CommunityRead
from src.db.communities.discussions import Discussion, DiscussionRead
from src.services.communities.visibility import visible_discussions_clause
from src.db.playgrounds import Playground, PlaygroundRead, PlaygroundAccessType
from src.db.podcasts.podcasts import Podcast, PodcastRead
from src.services.courses.courses import search_courses
from src.services.search.normalization import (
    LIKE_ESCAPE_CHAR,
    build_like_pattern,
    escape_like_wildcards,
)
from src.security.auth import resolve_acting_user_id
from src.security.org_auth import is_org_member
from src.security.rbac.resource_access import readable_communities_clause


class SearchDiscussionRead(DiscussionRead):
    """DiscussionRead plus the parent community UUID so the UI can deep-link
    to `/community/{uuid}/discussion/{uuid}` without another round trip."""

    community_uuid: str = ""


class SearchResult(BaseModel):
    """Paginated search result grouped by resource type.

    Each resource list is capped at `limit` per page; `total_*` holds the full
    count for the whole query so the UI can show per-tab totals.
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

    courses: List[CourseRead]
    folders: List[FolderRead]
    # SECURITY: the stripped projection, never ``UserRead``. Search is open to
    # every org member, and ``UserRead`` carries email / signup_method /
    # is_superadmin / extra_metadata (the answers to the org's custom signup
    # fields) — PII the member directory deliberately restricts to admins.
    users: List[UserReadPublic]
    communities: List[CommunityRead]
    discussions: List[SearchDiscussionRead]
    playgrounds: List[PlaygroundRead]
    podcasts: List[PodcastRead]

    total_courses: int = 0
    total_folders: int = 0
    total_users: int = 0
    total_communities: int = 0
    total_discussions: int = 0
    total_playgrounds: int = 0
    total_podcasts: int = 0


def _empty_result() -> SearchResult:
    return SearchResult(
        courses=[],
        folders=[],
        users=[],
        communities=[],
        discussions=[],
        playgrounds=[],
        podcasts=[],
    )


_escape_like_wildcards = escape_like_wildcards  # back-compat alias for existing tests


def _ilike_any(columns: Sequence[ColumnElement[Any]], pattern: str) -> ColumnElement[bool]:
    """Return a SQL boolean matching `pattern` against any of the given columns.

    Uses SQLAlchemy's `ilike`, which is parameterized and keeps the driver
    responsible for escaping — no string interpolation on user input.
    """
    return or_(*(column.ilike(pattern, escape=LIKE_ESCAPE_CHAR) for column in columns))


async def _paginate_and_count(
    db_session: AsyncSession,
    query,
    page: int,
    limit: int,
) -> tuple[list, int]:
    """Run `query` with LIMIT/OFFSET for the current page and return both the
    page rows (as scalar model instances) and the full unpaginated count in one
    helper.

    Note: only use this helper for single-model selects (e.g. ``select(Foo)``).
    Multi-column selects (e.g. ``select(Foo, Bar.col)``) return tuples and must
    be fetched with ``.all()`` directly.
    """
    offset = (page - 1) * limit
    rows = (await db_session.execute(query.offset(offset).limit(limit))).scalars().all()
    total = (await db_session.execute(
        select(func.count()).select_from(query.order_by(None).subquery())
    )).scalar_one()
    return list(rows), int(total)


async def _paginate_and_count_rows(
    db_session: AsyncSession,
    query,
    page: int,
    limit: int,
) -> tuple[list, int]:
    """Like ``_paginate_and_count`` but preserves multi-column ``Row`` tuples.

    Use this for selects that return more than one column, e.g.
    ``select(Discussion, Community.community_uuid)``.
    """
    offset = (page - 1) * limit
    rows = (await db_session.execute(query.offset(offset).limit(limit))).all()
    total = (await db_session.execute(
        select(func.count()).select_from(query.order_by(None).subquery())
    )).scalar_one()
    return list(rows), int(total)


def check_api_token_search_scope(org: Organization, current_user) -> None:
    """Tokens de API só buscam na própria org e com o direito ``search.read``.

    Compartilhado pela busca geral, pela busca por passagem e pela da Bíblia.
    """
    from fastapi import HTTPException, status

    if isinstance(current_user, APITokenUser):
        if org.id != current_user.org_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="API token cannot search in organizations outside its scope",
            )
        if current_user.rights:
            rights = current_user.rights
            if isinstance(rights, dict):
                search_rights = rights.get("search", {})
                has_permission = search_rights.get("action_read", False)
            else:
                search_rights = getattr(rights, "search", None)
                has_permission = bool(
                    search_rights and getattr(search_rights, "action_read", False)
                )
            if not has_permission:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="API token does not have search permission",
                )


async def search_across_org(
    request: Request,
    current_user: PublicUser | AnonymousUser | APITokenUser,
    org_slug: str,
    search_query: str,
    db_session: AsyncSession,
    page: int = 1,
    limit: int = 10,
) -> SearchResult:
    """Search across the org's resources with per-type access control.

    SECURITY:
    - Anonymous users see public content only; they cannot search users.
      N59: they get no communities and no discussions at all, public or not
      (``readable_communities_clause`` is false for them).
    - Authenticated non-members see public content only; they cannot search users.
    - Org members additionally see org-scoped non-public content where the
      resource itself doesn't restrict it further (e.g. unpublished items and
      usergroup-restricted playgrounds are always excluded from search).
    - Communities and their discussions follow the community READ rule of
      ``ResourceAccessChecker`` (public; usergroup-linked → group members only;
      no group → org members; admins/superadmins see all), via
      ``readable_communities_clause``.
    - User hits are serialized as ``UserReadPublic``, never ``UserRead``: search
      is open to every member, so it must not expose the PII the dedicated
      member directory restricts to admins.
    - Pattern matching goes through SQLAlchemy `ilike` — fully parameterized.
    - Limit is capped at 50 per page.
    """

    limit = min(limit, 50)

    pattern = build_like_pattern(search_query)

    org = (await db_session.execute(
        select(Organization).where(Organization.slug == org_slug)
    )).scalars().first()
    if not org:
        return _empty_result()

    check_api_token_search_scope(org, current_user)

    is_anon = isinstance(current_user, AnonymousUser)
    user_is_member = (
        not is_anon and await is_org_member(resolve_acting_user_id(current_user), org.id, db_session)
    )
    only_public = is_anon or not user_is_member

    # ── Courses ──────────────────────────────────────────────────────────────
    # `search_courses` already applies its own per-user access filter.
    courses = await search_courses(
        request, current_user, org_slug, search_query, db_session, page, limit
    )
    total_courses = len(courses)

    # ── Folders ──────────────────────────────────────────────────────────────
    folders_q = (
        select(Folder)
        .where(Folder.org_id == org.id)
        .where(_ilike_any([Folder.name, Folder.description], pattern))
    )
    if only_public:
        folders_q = folders_q.where(Folder.public == sa_true())
    folders, total_folders = await _paginate_and_count(
        db_session, folders_q, page, limit
    )

    # ── Users (org members only; anonymous and non-member traffic is denied) ─
    if only_public:
        users: list = []
        total_users = 0
    else:
        users_q = (
            select(User)
            .join(UserOrganization, and_(
                UserOrganization.user_id == User.id,
                UserOrganization.org_id == org.id,
            ))
            .where(
                _ilike_any(
                    [User.username, User.first_name, User.last_name, User.bio],
                    pattern,
                )
            )
        )

        # N55/N53: so aparece quem aceitou "Pessoas visiveis" (adulto, aceite
        # vigente) ou o proprio viewer, e nunca quem tem bloqueio com ele.
        from src.services.communities.bloqueios import relation_ids
        from src.services.communities.consentimento import consented_user_ids

        viewer_id = resolve_acting_user_id(current_user)
        visible_ids = await consented_user_ids(db_session, org.id)
        hidden_ids = await relation_ids(db_session, viewer_id, org.id)
        visible_ids = (visible_ids - hidden_ids) | {viewer_id}
        users_q = users_q.where(User.id.in_(list(visible_ids)))  # type: ignore[attr-defined]

        # Membership is what gates this, and in the shared demo everyone who
        # ever opened it is a member — so a two-letter query returned a roster
        # of real people, with their names, usernames, bios and avatars, to any
        # visitor. The seeded students remain searchable; they are the point.
        from src.services.demo.guards import hide_other_visitors

        if org.is_demo:
            users_q = hide_other_visitors(
                users_q, resolve_acting_user_id(current_user)
            )

        users, total_users = await _paginate_and_count(db_session, users_q, page, limit)

    # ── Communities ──────────────────────────────────────────────────────────
    # SECURITY: same READ rule as ``check_resource_access`` on a community,
    # expressed in SQL so pagination totals stay exact. A plain "public or org
    # member" filter leaked usergroup-restricted communities (e.g. the gender-
    # exclusive ones) and their discussions to every member of the org.
    # N59: para o visitante a cláusula é falsa — nem área nem post na busca.
    community_access = await readable_communities_clause(
        request, db_session, current_user, org, is_member=user_is_member
    )
    communities_q = (
        select(Community)
        .where(Community.org_id == org.id)
        .where(_ilike_any([Community.name, Community.description], pattern))
        .where(community_access)
    )
    communities, total_communities = await _paginate_and_count(
        db_session, communities_q, page, limit
    )

    # ── Discussions (inherit access from their community) ────────────────────
    discussions_q = (
        select(Discussion, Community.community_uuid)
        .join(Community, Community.id == Discussion.community_id)
        .where(Discussion.org_id == org.id)
        .where(_ilike_any([Discussion.title, Discussion.content], pattern))
        # Caderno privado: notas privadas só aparecem para o próprio autor
        .where(visible_discussions_clause(current_user))
        # Comunidades restritas por grupo: só quem pode ler a comunidade
        .where(community_access)
    )
    # Bloqueio: posts de quem a pessoa bloqueou não aparecem na busca.
    from src.services.communities.bloqueios import blocked_ids
    from src.services.communities.visibility import privacy_viewer_id

    blocked = await blocked_ids(db_session, privacy_viewer_id(current_user), org.id)
    if blocked:
        discussions_q = discussions_q.where(Discussion.author_id.not_in(blocked))  # type: ignore[attr-defined]
    discussions, total_discussions = await _paginate_and_count_rows(
        db_session, discussions_q, page, limit
    )

    # ── Playgrounds (published only; restricted are usergroup-gated elsewhere) ─
    playgrounds_q = (
        select(Playground)
        .where(Playground.org_id == org.id)
        .where(Playground.published == sa_true())
        .where(_ilike_any([Playground.name, Playground.description], pattern))
    )
    if only_public:
        playgrounds_q = playgrounds_q.where(
            Playground.access_type == PlaygroundAccessType.PUBLIC
        )
    else:
        playgrounds_q = playgrounds_q.where(
            Playground.access_type.in_([  # type: ignore[attr-defined]
                PlaygroundAccessType.PUBLIC,
                PlaygroundAccessType.AUTHENTICATED,
            ])
        )
    playgrounds, total_playgrounds = await _paginate_and_count(
        db_session, playgrounds_q, page, limit
    )

    # ── Podcasts ─────────────────────────────────────────────────────────────
    podcasts_q = (
        select(Podcast)
        .where(Podcast.org_id == org.id)
        .where(Podcast.published == sa_true())
        .where(_ilike_any([Podcast.name, Podcast.description, Podcast.tags], pattern))
    )
    if only_public:
        podcasts_q = podcasts_q.where(Podcast.public == sa_true())
    podcasts, total_podcasts = await _paginate_and_count(
        db_session, podcasts_q, page, limit
    )

    folder_reads = [FolderRead.model_validate(f) for f in folders]

    user_reads = [UserReadPublic.model_validate(u) for u in users]
    community_reads = [CommunityRead.model_validate(c) for c in communities]
    discussion_reads = [
        SearchDiscussionRead(
            **discussion.model_dump(),
            community_uuid=community_uuid or "",
        )
        for discussion, community_uuid in discussions
    ]

    playground_reads: list[PlaygroundRead] = []
    for pg in playgrounds:
        read = PlaygroundRead.model_validate(pg)
        read.org_uuid = org.org_uuid
        read.org_slug = org.slug
        playground_reads.append(read)

    podcast_reads = [PodcastRead(**p.model_dump(), authors=[]) for p in podcasts]

    return SearchResult(
        courses=courses,
        folders=folder_reads,
        users=user_reads,
        communities=community_reads,
        discussions=discussion_reads,
        playgrounds=playground_reads,
        podcasts=podcast_reads,
        total_courses=total_courses,
        total_folders=total_folders,
        total_users=total_users,
        total_communities=total_communities,
        total_discussions=total_discussions,
        total_playgrounds=total_playgrounds,
        total_podcasts=total_podcasts,
    )
