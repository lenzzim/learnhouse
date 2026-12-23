"""N59: a comunidade fica fechada para quem não tem login.

O visitante (``AnonymousUser``, ``user_id == 0``) não recebe conteúdo da
comunidade por nenhum caminho: lista de áreas, área, posts, comentários,
contagens, reações, busca geral, busca por passagem e pastas da biblioteca.
Mesmo numa área ``public=True``.

Continua igual: quem tem login (qualquer conta), o token de API, o link
compartilhado ``/compartilhado/{uuid}`` e os cursos públicos.

Nada de RBAC é mockado: as regras reais rodam contra o SQLite.
"""

from datetime import datetime
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException
from sqlmodel import select
from starlette.requests import Request

from src.db.communities.communities import Community
from src.db.communities.discussions import Discussion
from src.db.folders.folder_content import FolderContent
from src.db.folders.folders import Folder
from src.db.user_organizations import UserOrganization
from src.db.users import AnonymousUser, APITokenUser, PublicUser, User
from src.security.rbac import AccessAction, check_resource_access
from src.security.rbac.resource_access import readable_communities_clause
from src.services.communities import membros, social
from src.services.communities.comments import (
    create_comment,
    get_comment_count,
    get_comments_by_discussion,
)
from src.services.communities.communities import (
    get_communities_by_org,
    get_community,
    get_community_user_rights,
)
from src.services.communities.discussions import (
    get_discussion,
    get_discussions_by_community,
)
from src.services.communities.reactions import get_reactions
from src.services.folders.folders import get_folder, get_org_root_items, search_library
from src.services.search.passagens import buscar_por_passagem, indexar_discussao
from src.services.search.search import search_across_org


AREA_A = "community_area_a"
POST_A = "discussion_post_a"
TERMO = "palavrachave"


def _now() -> str:
    return str(datetime.now())


def _req() -> Request:
    return Request({"type": "http", "method": "GET", "path": "/", "headers": [], "query_string": b"",
                    "client": ("127.0.0.1", 1)})


@pytest.fixture(autouse=True)
def sem_efeitos_externos():
    with patch("src.services.communities.discussions.track", new_callable=AsyncMock), \
         patch("src.services.communities.discussions.dispatch_webhooks", new_callable=AsyncMock), \
         patch("src.services.communities.comments.dispatch_webhooks", new_callable=AsyncMock):
        yield


async def _user(db, org, *, id, username, role_id):
    u = User(
        id=id, username=username, first_name=username.title(), last_name="Teste",
        email=f"{username}@test.com", password="hashed_password",
        user_uuid=f"user_{username}", creation_date=_now(), update_date=_now(),
    )
    db.add(u)
    await db.commit()
    db.add(UserOrganization(user_id=u.id, org_id=org.id, role_id=role_id,
                            creation_date=_now(), update_date=_now()))
    await db.commit()
    return PublicUser(id=u.id, username=u.username, first_name=u.first_name,
                      last_name=u.last_name, email=u.email, user_uuid=u.user_uuid)


@pytest.fixture
async def mundo(db, org, admin_user, regular_user, user_role, course):
    """Área A pública e aberta, com um post que cita um salmo e um comentário."""
    autora = await _user(db, org, id=5, username="autora", role_id=user_role.id)
    area = Community(
        id=10, org_id=org.id, name=f"Área A {TERMO}", description=f"Descrição {TERMO}",
        public=True, thumbnail_image="", community_uuid=AREA_A, moderation_words=[],
        creation_date="2026-11-01", update_date="2026-11-01",
    )
    db.add(area)
    await db.commit()
    await db.refresh(area)
    post = Discussion(
        title=f"Post {TERMO}", content=f"Corpo {TERMO}, como em Sl 23:1.", label="general",
        community_id=area.id, org_id=org.id, author_id=autora.id,
        discussion_uuid=POST_A, upvote_count=0, edit_count=0, is_pinned=False,
        is_locked=False, visibility="public",
        creation_date="2026-11-10T00:00:00+00:00", update_date="2026-11-10T00:00:00+00:00",
    )
    db.add(post)
    await db.commit()
    await db.refresh(post)
    await indexar_discussao(db, post)
    await db.commit()
    await create_comment(_req(), POST_A, "Amém", regular_user, db)

    # Pasta pública da biblioteca com a área e o curso público dentro; a área
    # também fica na raiz da biblioteca.
    pasta = Folder(id=1, name="Pasta A", description="", public=True, org_id=org.id,
                   folder_uuid="folder_a", creation_date=_now(), update_date=_now())
    db.add(pasta)
    await db.commit()
    for folder_id, uuid in ((1, AREA_A), (1, course.course_uuid), (None, AREA_A)):
        db.add(FolderContent(folder_id=folder_id, resource_uuid=uuid, org_id=org.id, position=0,
                             creation_date=_now(), update_date=_now()))
    await db.commit()

    return dict(
        org=org, area=area, post=post, course=course, autora=autora,
        membro=regular_user, admin=admin_user, anon=AnonymousUser(),
    )


async def _busca(db, quem, termo=TERMO):
    with patch("src.services.search.search.search_courses", new_callable=AsyncMock, return_value=[]):
        return await search_across_org(_req(), quem, "test-org", termo, db)


def _token(m, **rights) -> APITokenUser:
    return APITokenUser(
        org_id=m["org"].id, created_by_user_id=m["membro"].id,
        rights={"search": {"action_read": True}, **rights},
    )


# ---------------------------------------------------------------------------
# Visitante: nada da comunidade
# ---------------------------------------------------------------------------


async def test_visitante_nao_lista_areas(db, mundo):
    m = mundo
    assert await get_communities_by_org(_req(), m["org"].id, m["anon"], db) == []


async def test_visitante_nao_le_area_nem_post_nem_comentarios(db, mundo):
    m = mundo
    chamadas = [
        lambda: get_community(_req(), AREA_A, m["anon"], db),
        lambda: get_discussion(_req(), POST_A, m["anon"], db),
        lambda: get_discussions_by_community(_req(), AREA_A, m["anon"], db),
        lambda: get_comments_by_discussion(_req(), POST_A, m["anon"], db),
        lambda: get_comment_count(_req(), POST_A, m["anon"], db),
        lambda: get_reactions(_req(), POST_A, m["anon"], db),
        lambda: social.get_faith_reactions(_req(), db, m["anon"], POST_A),
    ]
    for chamar in chamadas:
        with pytest.raises(HTTPException) as exc:
            await chamar()
        assert exc.value.status_code in (401, 403, 404)


async def test_regra_e_clausula_sql_negam_o_visitante(db, mundo):
    m = mundo
    for uuid in (AREA_A, POST_A):
        decisao = await check_resource_access(
            _req(), db, m["anon"], uuid, AccessAction.READ, raise_on_deny=False,
        )
        assert decisao.allowed is False
    clausula = await readable_communities_clause(_req(), db, m["anon"], m["org"])
    linhas = (await db.execute(select(Community).where(clausula))).scalars().all()
    assert linhas == []


async def test_visitante_busca_sem_comunidade(db, mundo):
    m = mundo
    r = await _busca(db, m["anon"])
    assert r.communities == [] and r.total_communities == 0
    assert r.discussions == [] and r.total_discussions == 0
    assert TERMO not in repr(r.model_dump())

    p = await buscar_por_passagem(_req(), m["anon"], "test-org", "Sl 23", db)
    assert p.discussions == [] and p.total == 0


async def test_visitante_sem_direito_de_leitura(db, mundo):
    m = mundo
    direitos = await get_community_user_rights(_req(), AREA_A, m["anon"], db)
    assert direitos["permissions"]["read"] is False
    assert direitos["access"]["via_public"] is False
    assert direitos["is_anonymous"] is True


async def test_visitante_nao_ve_area_nas_pastas_da_biblioteca(db, mundo):
    m = mundo
    pasta = await get_folder(_req(), "folder_a", m["anon"], db)
    tipos = {i.resource_type for i in pasta.items}
    assert tipos == {"courses"}
    raiz = await get_org_root_items(_req(), str(m["org"].id), m["anon"], db)
    assert all(i.resource_type != "communities" for i in raiz)
    busca = await search_library(_req(), str(m["org"].id), "Área A", m["anon"], db)
    assert busca["items"] == []


# ---------------------------------------------------------------------------
# Continua igual
# ---------------------------------------------------------------------------


async def test_logado_continua_lendo_tudo(db, mundo):
    m = mundo
    for quem in (m["membro"], m["autora"], m["admin"]):
        assert [c.community_uuid for c in await get_communities_by_org(_req(), m["org"].id, quem, db)] == [AREA_A]
        assert (await get_community(_req(), AREA_A, quem, db)).community_uuid == AREA_A
        assert (await get_discussion(_req(), POST_A, quem, db)).discussion_uuid == POST_A
        lista = await get_discussions_by_community(_req(), AREA_A, quem, db)
        assert [d.discussion_uuid for d in lista] == [POST_A]
        assert [c.content for c in await get_comments_by_discussion(_req(), POST_A, quem, db)] == ["Amém"]
        assert await get_comment_count(_req(), POST_A, quem, db) == 1
        direitos = await get_community_user_rights(_req(), AREA_A, quem, db)
        assert direitos["permissions"]["read"] is True

        r = await _busca(db, quem)
        assert [c.community_uuid for c in r.communities] == [AREA_A]
        assert [d.discussion_uuid for d in r.discussions] == [POST_A]
        p = await buscar_por_passagem(_req(), quem, "test-org", "Sl 23", db)
        assert [d.discussion_uuid for d in p.discussions] == [POST_A]

        pasta = await get_folder(_req(), "folder_a", quem, db)
        assert {i.resource_type for i in pasta.items} == {"courses", "communities"}


async def test_token_de_api_continua_igual(db, mundo):
    m = mundo
    com_direito = _token(m, communities={"action_read": True})
    r = await _busca(db, com_direito)
    assert [c.community_uuid for c in r.communities] == [AREA_A]
    assert [d.discussion_uuid for d in r.discussions] == [POST_A]
    assert (await get_discussion(_req(), POST_A, com_direito, db)).discussion_uuid == POST_A
    lista = await get_communities_by_org(_req(), m["org"].id, com_direito, db)
    assert [c.community_uuid for c in lista] == [AREA_A]

    sem_direito = _token(m)
    r = await _busca(db, sem_direito)
    assert r.communities == [] and r.discussions == []


async def test_compartilhado_continua_aberto(db, mundo):
    m = mundo
    previa = await membros.get_shared_post(db, m["org"].id, POST_A)
    assert previa.title == f"Post {TERMO}"
    assert previa.author_name == "Autora Teste"


async def test_curso_publico_continua_aberto(db, mundo):
    m = mundo
    decisao = await check_resource_access(
        _req(), db, m["anon"], m["course"].course_uuid, AccessAction.READ, raise_on_deny=False,
    )
    assert decisao.allowed is True
