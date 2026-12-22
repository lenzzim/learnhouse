from typing import List, Union
from uuid import uuid4
from datetime import datetime
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession
from fastapi import HTTPException, Request

from src.db.users import PublicUser, AnonymousUser, APITokenUser
from src.security.auth import resolve_acting_user_id
from src.db.organizations import Organization
from src.db.courses.courses import Course
from src.security.superadmin import is_user_superadmin
from src.db.communities.communities import (
    Community,
    CommunityCreate,
    CommunityRead,
    CommunityUpdate,
)
from src.db.usergroup_resources import UserGroupResource
from src.db.usergroup_user import UserGroupUser
from src.security.rbac import (
    check_resource_access,
    AccessAction,
    authorization_verify_if_user_is_anon,
    authorization_verify_based_on_org_admin_status,
    authorization_verify_based_on_roles,
    community_read_clause_for_user,
    is_enrolled_in_course,
)
from src.security.org_auth import is_org_member
from src.services.communities.audiencia import read_with_audience, with_audience


async def create_community(
    request: Request,
    org_id: int,
    community_object: CommunityCreate,
    current_user: Union[PublicUser, AnonymousUser, APITokenUser],
    db_session: AsyncSession,
) -> CommunityRead:
    """
    Create a new community in an organization.

    Requires admin/maintainer role in the organization.
    """
    # Verify user is not anonymous
    await authorization_verify_if_user_is_anon(current_user.id)

    # Verify org exists
    org_statement = select(Organization).where(Organization.id == org_id)
    org = (await db_session.execute(org_statement)).scalars().first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    # Check if user has permission to create communities using role-based permissions
    # This checks the actual database permissions (communities.action_create) instead of hardcoded role IDs
    has_create_permission = await authorization_verify_based_on_roles(
        request, current_user.id, "create", f"community_{org.org_uuid}", db_session
    )

    if not has_create_permission:
        raise HTTPException(
            status_code=403,
            detail="You don't have permission to create communities. Check your role permissions.",
        )

    # Create community
    community = Community(
        name=community_object.name,
        description=community_object.description,
        public=community_object.public,
        org_id=org_id,
        course_id=community_object.course_id,
        community_uuid=f"community_{uuid4()}",
        creation_date=str(datetime.now()),
        update_date=str(datetime.now()),
    )

    db_session.add(community)
    await db_session.commit()
    await db_session.refresh(community)

    return await read_with_audience(db_session, community)


async def get_community(
    request: Request,
    community_uuid: str,
    current_user: Union[PublicUser, AnonymousUser, APITokenUser],
    db_session: AsyncSession,
) -> CommunityRead:
    """
    Get a community by UUID.
    """
    # Get community
    statement = select(Community).where(Community.community_uuid == community_uuid)
    community = (await db_session.execute(statement)).scalars().first()

    if not community:
        raise HTTPException(status_code=404, detail="Community not found")

    # RBAC check
    await check_resource_access(request, db_session, current_user, community_uuid, AccessAction.READ)

    return await read_with_audience(db_session, community)


async def get_communities_by_org(
    request: Request,
    org_id: int,
    current_user: Union[PublicUser, AnonymousUser, APITokenUser],
    db_session: AsyncSession,
    page: int = 1,
    limit: int = 10,
) -> List[CommunityRead]:
    """
    Get paginated list of communities for an organization.

    SECURITY: Maximum limit enforced to prevent data dumping.
    """
    from src.services.communities.publicacao import pinned_first_order

    # Espaços fixados (``pinned_at``) vêm primeiro em todas as variantes, na
    # ordem em que foram fixados; depois os demais, do mais novo ao mais antigo.

    # SECURITY: Enforce maximum limit
    limit = min(limit, 50)
    page = max(page, 1)
    offset = (page - 1) * limit

    # Resolve to the token's creator for API-token callers so ownership /
    # admin / membership checks run against a real user_id.
    acting_user_id = resolve_acting_user_id(current_user)

    # N59: o visitante (sem login) não vê nenhuma área, nem as públicas. A
    # vitrine da página de entrada tem endpoint próprio, só com metadados.
    if isinstance(current_user, AnonymousUser):
        return []

    # Token de API sem criador (``acting_user_id == 0``): comportamento de
    # antes, só áreas públicas (comunidades de desafio exigem inscrição).
    if acting_user_id == 0:
        query = select(Community).where(
            Community.org_id == org_id,
            Community.public == True,
            Community.course_id.is_(None),  # type: ignore[union-attr]
        )
        query = query.order_by(*pinned_first_order(), Community.creation_date.desc(), Community.id.desc()).offset(offset).limit(limit)  # type: ignore
        communities = (await db_session.execute(query)).scalars().all()
        return await with_audience(db_session, communities)

    # Superadmins bypass admin check — they can see all communities
    if await is_user_superadmin(acting_user_id, db_session):
        query = select(Community).where(Community.org_id == org_id)
        query = query.order_by(*pinned_first_order(), Community.creation_date.desc(), Community.id.desc()).offset(offset).limit(limit)  # type: ignore
        communities = (await db_session.execute(query)).scalars().all()
        return await with_audience(db_session, communities)

    # Check if user has admin-level permissions (can read all communities)
    # First check role-based permissions, then fall back to org admin status.
    # NOTE: the RBAC helpers resolve the target org by UUID, so we must pass the
    # organization's org_uuid (e.g. "org_<uuid>"), not the numeric org_id.
    # Passing "org_<int>"/"community_<int>" never resolves an org, which made
    # both checks silently return False and dropped org admins/moderators into
    # the restricted member view (they could not see private communities).
    org_lookup = (
        await db_session.execute(select(Organization).where(Organization.id == org_id))
    ).scalars().first()
    if not org_lookup:
        raise HTTPException(status_code=404, detail="Organization not found")

    has_admin_read = await authorization_verify_based_on_roles(
        request, acting_user_id, "update", f"community_{org_lookup.org_uuid}", db_session
    )
    is_admin_or_maintainer = has_admin_read or await authorization_verify_based_on_org_admin_status(
        request, acting_user_id, "read", org_lookup.org_uuid, db_session
    )
    # ``org_lookup.org_uuid`` already carries the "org_" prefix expected by the
    # RBAC org resolver, so it is passed through unchanged above.

    if is_admin_or_maintainer:
        # Admins see all communities
        query = select(Community).where(Community.org_id == org_id)
        query = query.order_by(*pinned_first_order(), Community.creation_date.desc(), Community.id.desc()).offset(offset).limit(limit)  # type: ignore
        communities = (await db_session.execute(query)).scalars().all()
        return await with_audience(db_session, communities)

    # Regular users: the same READ rule ``check_resource_access`` applies to a
    # single community (public; usergroup-linked → group members only; no
    # linked group → members of THIS org). The previous inline query granted
    # "no linked group" communities to any signed-in account, so a member of
    # another tenant could list this org's members-only communities.
    is_member = await is_org_member(acting_user_id, org_id, db_session)
    query = (
        select(Community)
        .where(Community.org_id == org_id)
        .where(community_read_clause_for_user(acting_user_id, org_id, is_member))
        .order_by(*pinned_first_order(), Community.creation_date.desc(), Community.id.desc())
        .offset(offset)
        .limit(limit)
    )

    communities = (await db_session.execute(query)).scalars().all()
    return await with_audience(db_session, communities)


async def get_community_by_course(
    request: Request,
    course_uuid: str,
    current_user: Union[PublicUser, AnonymousUser, APITokenUser],
    db_session: AsyncSession,
) -> CommunityRead | None:
    """
    Get the community linked to a specific course.
    """
    # Get the course first
    course_statement = select(Course).where(Course.course_uuid == course_uuid)
    course = (await db_session.execute(course_statement)).scalars().first()

    if not course:
        raise HTTPException(status_code=404, detail="Course not found")

    # Find community linked to this course
    community_statement = select(Community).where(Community.course_id == course.id)
    community = (await db_session.execute(community_statement)).scalars().first()

    if not community:
        return None

    # Discipulei (auditoria v4): quem não pode ler a comunidade do curso (ex.:
    # desafio sem inscrição) recebe ``null``, como se o curso não tivesse
    # comunidade. Não revela nada e tira o 403 do console da página do curso.
    decision = await check_resource_access(
        request, db_session, current_user, community.community_uuid, AccessAction.READ,
        raise_on_deny=False,
    )
    if not decision.allowed:
        return None

    return await read_with_audience(db_session, community)


async def update_community(
    request: Request,
    community_uuid: str,
    community_object: CommunityUpdate,
    current_user: Union[PublicUser, AnonymousUser, APITokenUser],
    db_session: AsyncSession,
) -> CommunityRead:
    """
    Update a community.

    Requires admin/maintainer role.
    """
    # Get community
    statement = select(Community).where(Community.community_uuid == community_uuid)
    community = (await db_session.execute(statement)).scalars().first()

    if not community:
        raise HTTPException(status_code=404, detail="Community not found")

    # RBAC check
    await check_resource_access(request, db_session, current_user, community_uuid, AccessAction.UPDATE)

    # Update fields
    if community_object.name is not None:
        community.name = community_object.name
    if community_object.description is not None:
        community.description = community_object.description
    if community_object.public is not None:
        community.public = community_object.public
    if community_object.moderation_words is not None:
        community.moderation_words = community_object.moderation_words
    if community_object.moderation_settings is not None:
        from src.services.communities.publicacao import (
            SPACE_SETTING_KEYS,
            validate_space_settings,
            validate_space_usergroup,
        )

        incoming = dict(community_object.moderation_settings)
        # As regras v5 (quem publica, comentários, não compartilhável, fixado) moram no
        # mesmo JSON; um PUT só de moderação não pode apagá-las.
        previous = community.moderation_settings or {}
        for key in SPACE_SETTING_KEYS:
            if key not in incoming and key in previous:
                incoming[key] = previous[key]
        incoming = validate_space_settings(incoming, previous.get("pinned_at"))
        await validate_space_usergroup(db_session, community.org_id, incoming)
        community.moderation_settings = incoming

    # N59: campos de apresentação da área, só os enviados.
    from src.services.communities.areas import validar_campos_area

    enviados = {
        k: v
        for k, v in community_object.model_dump(exclude_unset=True).items()
        if k in ("secao", "ordem", "frase", "icone", "cor")
    }
    for chave, valor in validar_campos_area(enviados).items():
        setattr(community, chave, valor)

    community.update_date = str(datetime.now())

    db_session.add(community)
    await db_session.commit()
    await db_session.refresh(community)

    return await read_with_audience(db_session, community)


async def delete_community(
    request: Request,
    community_uuid: str,
    current_user: Union[PublicUser, AnonymousUser, APITokenUser],
    db_session: AsyncSession,
) -> dict:
    """
    Delete a community.

    Requires admin/maintainer role.
    """
    # Get community
    statement = select(Community).where(Community.community_uuid == community_uuid)
    community = (await db_session.execute(statement)).scalars().first()

    if not community:
        raise HTTPException(status_code=404, detail="Community not found")

    # RBAC check
    await check_resource_access(request, db_session, current_user, community_uuid, AccessAction.DELETE)

    await db_session.delete(community)
    await db_session.commit()

    return {"detail": "Community deleted"}


async def link_community_to_course(
    request: Request,
    community_uuid: str,
    course_uuid: str,
    current_user: Union[PublicUser, AnonymousUser, APITokenUser],
    db_session: AsyncSession,
) -> CommunityRead:
    """
    Link a community to a course.

    Requires admin/maintainer role.
    """
    # Get community
    statement = select(Community).where(Community.community_uuid == community_uuid)
    community = (await db_session.execute(statement)).scalars().first()

    if not community:
        raise HTTPException(status_code=404, detail="Community not found")

    # RBAC check
    await check_resource_access(request, db_session, current_user, community_uuid, AccessAction.UPDATE)

    # Get the course
    course_statement = select(Course).where(Course.course_uuid == course_uuid)
    course = (await db_session.execute(course_statement)).scalars().first()

    if not course:
        raise HTTPException(status_code=404, detail="Course not found")

    # Check if course belongs to same org
    if course.org_id != community.org_id:
        raise HTTPException(
            status_code=400,
            detail="Course must belong to the same organization as the community",
        )

    # Check if another community is already linked to this course
    existing_statement = select(Community).where(
        Community.course_id == course.id,
        Community.id != community.id
    )
    existing = (await db_session.execute(existing_statement)).scalars().first()

    if existing:
        raise HTTPException(
            status_code=400,
            detail="This course already has a linked community",
        )

    community.course_id = course.id
    community.update_date = str(datetime.now())

    db_session.add(community)
    await db_session.commit()
    await db_session.refresh(community)

    return await read_with_audience(db_session, community)


async def unlink_community_from_course(
    request: Request,
    community_uuid: str,
    current_user: Union[PublicUser, AnonymousUser, APITokenUser],
    db_session: AsyncSession,
) -> CommunityRead:
    """
    Unlink a community from its course.

    Requires admin/maintainer role.
    """
    # Get community
    statement = select(Community).where(Community.community_uuid == community_uuid)
    community = (await db_session.execute(statement)).scalars().first()

    if not community:
        raise HTTPException(status_code=404, detail="Community not found")

    # RBAC check
    await check_resource_access(request, db_session, current_user, community_uuid, AccessAction.UPDATE)

    community.course_id = None
    community.update_date = str(datetime.now())

    db_session.add(community)
    await db_session.commit()
    await db_session.refresh(community)

    return await read_with_audience(db_session, community)


async def get_community_user_rights(
    request: Request,
    community_uuid: str,
    current_user: Union[PublicUser, AnonymousUser, APITokenUser],
    db_session: AsyncSession,
) -> dict:
    """
    Get detailed user rights for a specific community.

    Returns comprehensive rights information for UI feature toggling.
    """
    # Check if community exists
    statement = select(Community).where(Community.community_uuid == community_uuid)
    community = (await db_session.execute(statement)).scalars().first()

    if not community:
        raise HTTPException(status_code=404, detail="Community not found")

    # API tokens report rights under their creator's identity.
    acting_user_id = resolve_acting_user_id(current_user)

    # Initialize rights object
    rights = {
        "community_uuid": community_uuid,
        "user_id": acting_user_id,
        "is_anonymous": acting_user_id == 0,
        "permissions": {
            "read": False,
            "create": False,
            "update": False,
            "delete": False,
            "create_discussion": False,
            "comment": False,
        },
        "ownership": {
            "is_admin": False,
            "is_maintainer_role": False,
        },
        "access": {
            "via_public": False,
            "via_usergroups": [],
            "has_usergroup_restriction": False,
            # Comunidade de desafio: ligada a um curso, só para inscritos.
            "requires_enrollment": community.course_id is not None,
            "is_enrolled": False,
            # Só preenchido quando a pessoa pode ver o curso (para o botão
            # "Inscrever-se"); nunca revela o curso de um desafio restrito.
            "course_uuid": None,
        },
    }

    # Handle anonymous users. N59: o visitante (sem login) não lê nenhuma área,
    # nem as públicas (mesma regra de ``check_resource_access``). Token de API
    # sem criador mantém o comportamento de antes.
    if acting_user_id == 0:
        if (
            isinstance(current_user, APITokenUser)
            and community.public
            and community.course_id is None
        ):
            rights["permissions"]["read"] = True
            rights["access"]["via_public"] = True
        return rights

    # Check community access method
    rights["access"]["via_public"] = community.public

    # Check UserGroups access
    usergroup_stmt = select(UserGroupResource).where(
        UserGroupResource.resource_uuid == community_uuid
    )
    usergroup_resources = (await db_session.execute(usergroup_stmt)).scalars().all()

    if usergroup_resources:
        rights["access"]["has_usergroup_restriction"] = True
        usergroup_ids = [ugr.usergroup_id for ugr in usergroup_resources]

        membership_stmt = select(UserGroupUser).where(
            UserGroupUser.usergroup_id.in_(usergroup_ids),
            UserGroupUser.user_id == acting_user_id
        )
        user_memberships = (await db_session.execute(membership_stmt)).scalars().all()
        rights["access"]["via_usergroups"] = [m.usergroup_id for m in user_memberships]

    # Check admin/maintainer role using role-based permissions
    has_update_permission = await authorization_verify_based_on_roles(
        request, acting_user_id, "update", community_uuid, db_session
    )
    is_admin_or_maintainer = has_update_permission or await authorization_verify_based_on_org_admin_status(
        request, acting_user_id, "update", community_uuid, db_session
    )

    # Check if user has access via public, UserGroups, or admin status
    has_access = (
        community.public or
        not rights["access"]["has_usergroup_restriction"] or
        len(rights["access"]["via_usergroups"]) > 0 or
        is_admin_or_maintainer
    )

    # Comunidade de desafio: além disso, só inscritos no curso (ou admins).
    if community.course_id is not None:
        is_enrolled = await is_enrolled_in_course(db_session, community.course_id, acting_user_id)
        rights["access"]["is_enrolled"] = is_enrolled
        course = (await db_session.execute(
            select(Course).where(Course.id == community.course_id)
        )).scalars().first()
        if course:
            course_access = await check_resource_access(
                request, db_session, current_user, course.course_uuid,
                AccessAction.READ, raise_on_deny=False,
            )
            if course_access.allowed:
                rights["access"]["course_uuid"] = course.course_uuid
        if not (is_enrolled or is_admin_or_maintainer):
            has_access = False

    if has_access:
        rights["permissions"]["read"] = True
        # Blog só para autores (N45) e comentários desligáveis pelo admin.
        from src.services.communities.publicacao import can_comment, can_post, post_policy

        rights["permissions"]["create_discussion"] = await can_post(db_session, acting_user_id, community)
        rights["permissions"]["comment"] = await can_comment(db_session, acting_user_id, community)
        rights["access"]["post_policy"] = post_policy(community)

    if is_admin_or_maintainer:
        rights["ownership"]["is_admin"] = True
        rights["ownership"]["is_maintainer_role"] = True
        rights["permissions"]["create"] = True
        rights["permissions"]["update"] = True
        rights["permissions"]["delete"] = True

    return rights
