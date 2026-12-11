from typing import List, Union
from uuid import uuid4
from datetime import datetime
from sqlalchemy import or_
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession
from fastapi import HTTPException, Request

from src.db.users import PublicUser, AnonymousUser, APITokenUser, User, UserReadAuthor
from src.db.communities.communities import Community
from src.db.communities.discussions import Discussion
from src.db.communities.discussion_comments import (
    DiscussionComment,
    DiscussionCommentReadWithVoteStatus,
    DiscussionCommentUpdate,
)
from src.services.communities.comment_votes import get_user_votes_for_comments
from src.security.rbac import check_resource_access, AccessAction, authorization_verify_if_user_is_anon
from src.services.communities.visibility import (
    ensure_discussion_open_for_interaction,
    ensure_discussion_visible,
    privacy_viewer_id,
)
from src.services.communities.moderation import validate_comment_content, enforce_auto_lock
from src.services.webhooks.dispatch import dispatch_webhooks
from src.services.communities.social import notify_mentions
from src.services.communities.publicacao import ensure_can_comment
from src.services.communities.bloqueios import blocked_ids, ensure_can_interact
from src.services.communities import moderacao


async def create_comment(
    request: Request,
    discussion_uuid: str,
    content: str,
    current_user: Union[PublicUser, AnonymousUser, APITokenUser],
    db_session: AsyncSession,
) -> DiscussionCommentReadWithVoteStatus:
    """
    Create a new comment on a discussion.

    Requires authenticated user who can read the community.
    """
    # Verify user is not anonymous
    await authorization_verify_if_user_is_anon(current_user.id)

    # Get the discussion
    discussion_statement = select(Discussion).where(
        Discussion.discussion_uuid == discussion_uuid
    )
    discussion = (await db_session.execute(discussion_statement)).scalars().first()

    if not discussion:
        raise HTTPException(status_code=404, detail="Discussion not found")

    # Caderno privado: sem comentários/votos/reações (404 p/ outros, 403 p/ autor)
    ensure_discussion_open_for_interaction(discussion, current_user)
    # Bloqueado não comenta no post de quem o bloqueou (N53, A3).
    await ensure_can_interact(db_session, getattr(current_user, "id", None), [discussion.author_id], discussion.org_id)

    # Get the community and check read access
    community_statement = select(Community).where(
        Community.id == discussion.community_id
    )
    community = (await db_session.execute(community_statement)).scalars().first()

    if not community:
        raise HTTPException(status_code=404, detail="Community not found")

    # Lazily lock stale threads when auto_lock_days is set
    await enforce_auto_lock(discussion, community, db_session)

    # Check if discussion is locked (including freshly auto-locked)
    if discussion.is_locked:
        raise HTTPException(
            status_code=403,
            detail="This discussion is locked and cannot receive new comments"
        )

    await check_resource_access(
        request, db_session, current_user, community.community_uuid, AccessAction.READ
    )

    # Post de quem a pessoa bloqueou ou fora do ar pela moderação: 404.
    await moderacao.ensure_discussion_reachable(db_session, discussion, current_user)

    # Comentários continuam abertos, a menos que o admin desligue (N45).
    await ensure_can_comment(db_session, current_user.id, community)

    # Check content moderation
    await validate_comment_content(content, community.id, db_session)

    # Create comment
    comment = DiscussionComment(
        content=content,
        discussion_id=discussion.id,
        author_id=current_user.id,
        comment_uuid=f"comment_{uuid4()}",
        creation_date=str(datetime.now()),
        update_date=str(datetime.now()),
    )

    db_session.add(comment)
    # Filtro de termos: com termo da lista, o comentário vai para revisão.
    await moderacao.screen_comment(db_session, comment, discussion)
    await db_session.commit()
    await db_session.refresh(comment)

    # Get author info
    author_statement = select(User).where(User.id == comment.author_id)
    author = (await db_session.execute(author_statement)).scalars().first()

    await dispatch_webhooks(
        event_name="comment_created",
        org_id=community.org_id,
        data={
            "user": {"user_uuid": current_user.user_uuid, "email": current_user.email, "username": current_user.username},
            "comment": {"comment_uuid": comment.comment_uuid},
            "discussion": {"discussion_uuid": discussion.discussion_uuid, "title": discussion.title},
            "community": {"community_uuid": community.community_uuid},
        },
    )

    # Menções @nome (N39): só notifica quem pode ler este espaço.
    await notify_mentions(request, db_session, current_user.id, discussion, comment.content, comment=comment)

    return DiscussionCommentReadWithVoteStatus(
        **comment.model_dump(),
        author=UserReadAuthor.model_validate(author.model_dump()) if author else None,
        has_voted=False,  # User just created it, hasn't voted yet
    )


async def get_comments_by_discussion(
    request: Request,
    discussion_uuid: str,
    current_user: Union[PublicUser, AnonymousUser, APITokenUser],
    db_session: AsyncSession,
    page: int = 1,
    limit: int = 50,
) -> List[DiscussionCommentReadWithVoteStatus]:
    """
    Get paginated list of comments for a discussion.
    """
    # Get the discussion
    discussion_statement = select(Discussion).where(
        Discussion.discussion_uuid == discussion_uuid
    )
    discussion = (await db_session.execute(discussion_statement)).scalars().first()

    if not discussion:
        raise HTTPException(status_code=404, detail="Discussion not found")

    # Caderno privado: só o autor lê (404 para os demais)
    ensure_discussion_visible(discussion, current_user)

    # Get the community and check read access
    community_statement = select(Community).where(
        Community.id == discussion.community_id
    )
    community = (await db_session.execute(community_statement)).scalars().first()

    if not community:
        raise HTTPException(status_code=404, detail="Community not found")

    await check_resource_access(
        request, db_session, current_user, community.community_uuid, AccessAction.READ
    )

    # Post de quem a pessoa bloqueou ou fora do ar pela moderação: 404.
    await moderacao.ensure_discussion_reachable(db_session, discussion, current_user)

    offset = (page - 1) * limit

    # Get comments
    query = (
        select(DiscussionComment)
        .where(DiscussionComment.discussion_id == discussion.id)
        .order_by(DiscussionComment.creation_date.asc())  # type: ignore
        .offset(offset)
        .limit(limit)
    )
    query = await _visible_comments(query, discussion, current_user, db_session)

    comments = (await db_session.execute(query)).scalars().all()

    # Batch fetch authors
    author_ids = [c.author_id for c in comments]
    authors_query = select(User).where(User.id.in_(author_ids))  # type: ignore
    authors = (await db_session.execute(authors_query)).scalars().all()
    authors_map = {a.id: a for a in authors}

    # Get user's votes for these comments
    comment_ids = [c.id for c in comments]
    user_votes = await get_user_votes_for_comments(
        comment_ids, current_user.id, db_session
    )

    # Build response
    result = []
    for comment in comments:
        author = authors_map.get(comment.author_id)
        result.append(
            DiscussionCommentReadWithVoteStatus(
                **comment.model_dump(),
                author=UserReadAuthor.model_validate(author.model_dump()) if author else None,
                has_voted=user_votes.get(comment.id, False),
            )
        )

    return result


async def update_comment(
    request: Request,
    comment_uuid: str,
    comment_update: DiscussionCommentUpdate,
    current_user: Union[PublicUser, AnonymousUser, APITokenUser],
    db_session: AsyncSession,
) -> DiscussionCommentReadWithVoteStatus:
    """
    Update a comment.

    Requires comment author or admin role.
    """
    await authorization_verify_if_user_is_anon(current_user.id)

    # Get the comment
    comment_statement = select(DiscussionComment).where(
        DiscussionComment.comment_uuid == comment_uuid
    )
    comment = (await db_session.execute(comment_statement)).scalars().first()

    if not comment:
        raise HTTPException(status_code=404, detail="Comment not found")

    # Check if user is the author
    if comment.author_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="You can only edit your own comments"
        )

    # Get the discussion to find community for moderation
    discussion_statement = select(Discussion).where(
        Discussion.id == comment.discussion_id
    )
    discussion = (await db_session.execute(discussion_statement)).scalars().first()

    # Caderno privado: fio oculto não aceita edição de quem não é o autor da nota
    if discussion:
        ensure_discussion_visible(discussion, current_user)

    # Check content moderation for updated content
    if comment_update.content is not None and discussion:
        await validate_comment_content(
            comment_update.content, discussion.community_id, db_session
        )

    old_content = comment.content

    # Update fields
    if comment_update.content is not None:
        comment.content = comment_update.content

    comment.update_date = str(datetime.now())

    db_session.add(comment)
    if discussion and comment_update.content is not None:
        # Filtro de termos: edição com termo da lista vai para revisão.
        await moderacao.screen_comment(db_session, comment, discussion)
    await db_session.commit()
    await db_session.refresh(comment)

    if discussion and comment_update.content is not None:
        await notify_mentions(
            request, db_session, current_user.id, discussion, comment.content, old_content, comment=comment
        )

    # Get author info
    author_statement = select(User).where(User.id == comment.author_id)
    author = (await db_session.execute(author_statement)).scalars().first()

    # Get user's vote status
    user_votes = await get_user_votes_for_comments(
        [comment.id], current_user.id, db_session
    )

    return DiscussionCommentReadWithVoteStatus(
        **comment.model_dump(),
        author=UserReadAuthor.model_validate(author.model_dump()) if author else None,
        has_voted=user_votes.get(comment.id, False),
    )


async def delete_comment(
    request: Request,
    comment_uuid: str,
    current_user: Union[PublicUser, AnonymousUser, APITokenUser],
    db_session: AsyncSession,
) -> dict:
    """
    Delete a comment.

    Requires comment author or admin role.
    """
    await authorization_verify_if_user_is_anon(current_user.id)

    # Get the comment
    comment_statement = select(DiscussionComment).where(
        DiscussionComment.comment_uuid == comment_uuid
    )
    comment = (await db_session.execute(comment_statement)).scalars().first()

    if not comment:
        raise HTTPException(status_code=404, detail="Comment not found")

    # Get discussion to check community admin status
    discussion_statement = select(Discussion).where(
        Discussion.id == comment.discussion_id
    )
    discussion = (await db_session.execute(discussion_statement)).scalars().first()

    # Check if user is the author or has admin rights
    is_author = comment.author_id == current_user.id

    if not is_author:
        # Caderno privado: moderadores não agem sobre notas que não enxergam.
        # (O autor do comentário sempre pode apagar o próprio comentário.)
        if discussion:
            ensure_discussion_visible(discussion, current_user)
        # Check if user is admin of the community
        if discussion:
            community_statement = select(Community).where(
                Community.id == discussion.community_id
            )
            community = (await db_session.execute(community_statement)).scalars().first()

            if community:
                try:
                    await check_resource_access(
                        request, db_session, current_user, community.community_uuid, AccessAction.DELETE
                    )
                except HTTPException:
                    raise HTTPException(
                        status_code=403,
                        detail="You can only delete your own comments"
                    )
            else:
                raise HTTPException(
                    status_code=403,
                    detail="You can only delete your own comments"
                )
        else:
            raise HTTPException(
                status_code=403,
                detail="You can only delete your own comments"
            )

    # Resposta útil apagada: a pergunta volta a ficar sem resposta marcada.
    if discussion and discussion.accepted_comment_id == comment.id:
        discussion.accepted_comment_id = None
        db_session.add(discussion)

    await moderacao.forget_item(db_session, "comment", comment.id)
    await db_session.delete(comment)
    await db_session.commit()

    return {"detail": "Comment deleted"}


async def get_comment_count(
    request: Request,
    discussion_uuid: str,
    current_user: Union[PublicUser, AnonymousUser, APITokenUser],
    db_session: AsyncSession,
) -> int:
    """
    Get the count of comments for a discussion.

    The caller must be able to READ the parent community; otherwise the count
    would leak activity from private communities to anyone who can guess a
    discussion uuid. This mirrors the authorization of ``get_discussion``.
    """
    discussion_statement = select(Discussion).where(
        Discussion.discussion_uuid == discussion_uuid
    )
    discussion = (await db_session.execute(discussion_statement)).scalars().first()

    if not discussion:
        raise HTTPException(status_code=404, detail="Discussion not found")

    # Caderno privado: só o autor lê (404 para os demais)
    ensure_discussion_visible(discussion, current_user)

    community = (await db_session.execute(
        select(Community).where(Community.id == discussion.community_id)
    )).scalars().first()
    if not community:
        raise HTTPException(status_code=404, detail="Community not found")

    await check_resource_access(
        request, db_session, current_user, community.community_uuid, AccessAction.READ
    )

    from sqlalchemy import func
    count_statement = select(func.count(DiscussionComment.id)).where(
        DiscussionComment.discussion_id == discussion.id
    )
    count_statement = await _visible_comments(count_statement, discussion, current_user, db_session)
    count = (await db_session.execute(count_statement)).scalar_one_or_none()

    return count or 0


async def _visible_comments(query, discussion: Discussion, current_user, db_session: AsyncSession):
    """Comentários que a pessoa vê: sem os de quem ela bloqueou e sem os que
    estão fora do ar pela moderação (o autor vê os próprios, com o aviso; a
    Equipe vê todos, para revisar no contexto)."""
    viewer_id = privacy_viewer_id(current_user)
    blocked = await blocked_ids(db_session, viewer_id, discussion.org_id)
    if blocked:
        query = query.where(DiscussionComment.author_id.not_in(blocked))  # type: ignore[attr-defined]
    if not (viewer_id and await moderacao.is_moderator(db_session, viewer_id, discussion.org_id)):
        on_air = DiscussionComment.moderation_state.is_(None)  # type: ignore[union-attr]
        query = query.where(or_(on_air, DiscussionComment.author_id == viewer_id) if viewer_id else on_air)
    return query
