"""Denunciar e bloquear (requisito das lojas para conteúdo gerado por usuário).

Cobre: denúncia idempotente, sigilo de quem denunciou, bloqueio escondendo
conteúdo nas listagens e na página Pessoas, menção suprimida, permissões da
fila (membro comum recebe 403), ocultação automática no limiar, filtro de
termos mandando para revisão (sem recusar), decisões registradas (quem e
quando), ocultação reversível e o contato publicado.

Nada de RBAC é mockado: as regras reais rodam contra o SQLite. Cada chamada
usa um ``Request`` novo (o checker é memorizado por requisição). Nomes e
e-mails são fictícios.
"""

import json
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException
from sqlmodel import select
from starlette.requests import Request

from src.db.communities.communities import Community
from src.db.communities.discussion_comments import DiscussionComment
from src.db.communities.discussions import Discussion
from src.db.communities.membros import CommunityOrgSettings
from src.db.communities.moderacao import (
    ContentReport,
    ModerationAction,
    ModerationCase,
    ModerationSettingsUpdate,
    ReportCreate,
    UserBlock,
)
from src.db.communities.social import CommunityNotification, ConsentAccept, ProfileUpdate, UserFollow
from src.db.user_organizations import UserOrganization
from src.db.usergroup_user import UserGroupUser
from src.db.usergroups import UserGroup
from src.db.users import PublicUser, User
from src.services.communities import bloqueios, consentimento, moderacao, social
from src.services.communities.comments import create_comment, get_comments_by_discussion
from src.services.communities.discussions import (
    create_discussion,
    get_discussion,
    get_discussions_by_community,
)


C_GERAL = "community_geral_mod"


def _now() -> str:
    return str(datetime.now())


def _req() -> Request:
    return Request({"type": "http", "method": "GET", "path": "/", "headers": [], "query_string": b""})


# Contas "antigas" por padrão: conta nova (menos de 24 h) não pesa na
# ocultação automática (ajuste A4 da N53).
CONTA_ANTIGA = "2026-01-01 00:00:00"


async def _user(db, org, *, id, username, role_id, criado_em=CONTA_ANTIGA):
    u = User(
        id=id, username=username, first_name=username.title(), last_name="Teste",
        email=f"{username}@example.com", password="hashed_password",
        user_uuid=f"user_{username}", creation_date=criado_em, update_date=criado_em,
    )
    db.add(u)
    await db.commit()
    db.add(UserOrganization(user_id=u.id, org_id=org.id, role_id=role_id,
                            creation_date=_now(), update_date=_now()))
    await db.commit()
    return PublicUser(id=u.id, username=u.username, first_name=u.first_name,
                      last_name=u.last_name, email=u.email, user_uuid=u.user_uuid)


async def _discussion(db, community, author_id, *, uuid, content="Corpo do post", title=None):
    d = Discussion(
        title=title or f"Post {uuid}", content=content, label="general",
        community_id=community.id, org_id=community.org_id, author_id=author_id,
        discussion_uuid=uuid, upvote_count=0, edit_count=0, is_pinned=False,
        is_locked=False, visibility="public",
        creation_date="2026-12-01T00:00:00+00:00", update_date="2026-12-01T00:00:00+00:00",
    )
    db.add(d)
    await db.commit()
    await db.refresh(d)
    return d


async def _comment(db, discussion, author_id, *, uuid, content="Um comentário"):
    c = DiscussionComment(
        content=content, discussion_id=discussion.id, author_id=author_id,
        comment_uuid=uuid, creation_date="2026-12-01T01:00:00", update_date="2026-12-01T01:00:00",
    )
    db.add(c)
    await db.commit()
    await db.refresh(c)
    return c


@pytest.fixture
def sem_efeitos_externos():
    with patch("src.services.communities.discussions.track", new_callable=AsyncMock), \
         patch("src.services.communities.discussions.dispatch_webhooks", new_callable=AsyncMock), \
         patch("src.services.communities.comments.dispatch_webhooks", new_callable=AsyncMock), \
         patch("src.services.communities.visibility.track", new_callable=AsyncMock), \
         patch("src.services.communities.visibility.dispatch_webhooks", new_callable=AsyncMock):
        yield


@pytest.fixture
async def mundo(db, org, admin_user, regular_user, user_role):
    """
    - ``geral``: espaço público da org.
    - ``autora`` publica; ``leitor``, ``terceiro`` e ``quarto`` leem;
      ``equipe1`` está no grupo de moderadores (Moderação); ``escritor`` está
      só no grupo de autores do blog (Equipe) e **não** modera;
      ``regular_user`` é membro comum; ``admin_user`` é admin.
    """
    autora = await _user(db, org, id=5, username="autora", role_id=user_role.id)
    leitor = await _user(db, org, id=6, username="leitor", role_id=user_role.id)
    terceiro = await _user(db, org, id=7, username="terceiro", role_id=user_role.id)
    quarto = await _user(db, org, id=8, username="quarto", role_id=user_role.id)
    equipe1 = await _user(db, org, id=9, username="equipe1", role_id=user_role.id)
    escritor = await _user(db, org, id=11, username="escritor", role_id=user_role.id)

    autores = UserGroup(id=1, org_id=org.id, name="Equipe", description="",
                        usergroup_uuid="usergroup_equipe", creation_date=_now(), update_date=_now())
    moderadores = UserGroup(id=2, org_id=org.id, name="Moderação", description="",
                            usergroup_uuid="usergroup_moderacao", creation_date=_now(), update_date=_now())
    db.add(autores)
    db.add(moderadores)
    await db.commit()
    db.add(UserGroupUser(usergroup_id=autores.id, user_id=escritor.id, org_id=org.id,
                         creation_date=_now(), update_date=_now()))
    db.add(UserGroupUser(usergroup_id=moderadores.id, user_id=equipe1.id, org_id=org.id,
                         creation_date=_now(), update_date=_now()))
    db.add(CommunityOrgSettings(org_id=org.id, authors_usergroup_id=autores.id,
                                moderators_usergroup_id=moderadores.id,
                                creation_date=_now(), update_date=_now()))
    await db.commit()

    geral = Community(
        id=10, org_id=org.id, name="Geral", description="Geral", public=True,
        thumbnail_image="", community_uuid=C_GERAL, moderation_words=[],
        creation_date="2026-12-01", update_date="2026-12-01",
    )
    db.add(geral)
    await db.commit()
    await db.refresh(geral)

    post = await _discussion(db, geral, autora.id, uuid="discussion_da_autora")
    outro = await _discussion(db, geral, leitor.id, uuid="discussion_do_leitor")
    comentario = await _comment(db, outro, autora.id, uuid="comment_da_autora")

    return dict(
        org=org, admin=admin_user, membro=regular_user, autora=autora, leitor=leitor,
        terceiro=terceiro, quarto=quarto, equipe1=equipe1, escritor=escritor, geral=geral,
        post=post, outro=outro, comentario=comentario,
    )


async def _denunciar(db, quem, org, tipo, uuid, motivo="spam", detalhes=None):
    return await moderacao.create_report(
        _req(), db, quem, org.id, ReportCreate(target_type=tipo, target_uuid=uuid, reason=motivo, details=detalhes)
    )


async def _uuids_no_espaco(db, quem):
    lista = await get_discussions_by_community(_req(), C_GERAL, quem, db)
    return sorted(d.discussion_uuid for d in lista)


async def _fila(db, quem, org, status="open"):
    return await moderacao.list_cases(_req(), db, quem, org.id, status)


async def _ligar(db, user, org):
    await consentimento.accept_consent(db, user, org.id, ConsentAccept(birth_month="1990-01", birth_day=15))
    await social.update_my_profile(db, user, org.id, ProfileUpdate(bio="Oi"))


# ---------------------------------------------------------------------------
# Denunciar
# ---------------------------------------------------------------------------


async def test_denuncia_e_idempotente(db, mundo):
    m, org = mundo, mundo["org"]
    r1 = await _denunciar(db, m["leitor"], org, "discussion", "discussion_da_autora", "spam")
    r2 = await _denunciar(db, m["leitor"], org, "discussion", "discussion_da_autora", "harassment", "de novo")
    assert r1.model_dump() == r2.model_dump() == {"received": True}

    reports = (await db.execute(select(ContentReport))).scalars().all()
    assert len(reports) == 1
    # A primeira denúncia vale: repetir não troca o motivo.
    assert reports[0].reason == "spam"
    cases = (await db.execute(select(ModerationCase))).scalars().all()
    assert len(cases) == 1

    fila = await _fila(db, m["admin"], org)
    assert fila.total == 1
    assert fila.cases[0].pending_reports == 1
    assert fila.cases[0].reasons == {"spam": 1}


async def test_denuncia_valida_motivo_texto_e_dono(db, mundo):
    m, org = mundo, mundo["org"]
    with pytest.raises(HTTPException) as exc:
        await _denunciar(db, m["leitor"], org, "discussion", "discussion_da_autora", "qualquer")
    assert exc.value.status_code == 422
    with pytest.raises(HTTPException) as exc:
        await _denunciar(db, m["leitor"], org, "discussion", "discussion_da_autora", "other", "x" * 501)
    assert exc.value.status_code == 422
    # 500 caracteres passam (motivo "outro" com texto opcional).
    await _denunciar(db, m["leitor"], org, "discussion", "discussion_da_autora", "other", "y" * 500)
    # Ninguém denuncia o próprio conteúdo.
    with pytest.raises(HTTPException) as exc:
        await _denunciar(db, m["autora"], org, "discussion", "discussion_da_autora")
    assert exc.value.status_code == 422
    # Item inexistente: 404.
    with pytest.raises(HTTPException) as exc:
        await _denunciar(db, m["leitor"], org, "comment", "comment_que_nao_existe")
    assert exc.value.status_code == 404


async def test_denuncia_de_comentario_e_de_perfil(db, mundo):
    m, org = mundo, mundo["org"]
    await _denunciar(db, m["leitor"], org, "comment", "comment_da_autora", "offensive")
    # Perfil só pode ser denunciado se estiver visível para quem denuncia.
    with pytest.raises(HTTPException) as exc:
        await _denunciar(db, m["leitor"], org, "profile", "user_autora", "personal_data")
    assert exc.value.status_code == 404
    await _ligar(db, m["autora"], org)
    await _denunciar(db, m["leitor"], org, "profile", "user_autora", "personal_data")

    fila = await _fila(db, m["admin"], org)
    tipos = sorted(c.target_type for c in fila.cases)
    assert tipos == ["comment", "profile"]


async def test_quem_denunciou_nunca_e_revelado(db, mundo):
    m, org = mundo, mundo["org"]
    await _denunciar(db, m["leitor"], org, "discussion", "discussion_da_autora", "other", "texto livre")
    await _denunciar(db, m["terceiro"], org, "discussion", "discussion_da_autora", "spam")

    marcas = ["user_leitor", "leitor@example.com", "user_terceiro", "terceiro@example.com"]

    # A fila (Equipe) mostra contagem, motivos e o texto, mas não quem.
    fila = await _fila(db, m["equipe1"], org)
    dump = json.dumps(fila.model_dump(), ensure_ascii=False)
    assert fila.cases[0].pending_reports == 2
    assert "texto livre" in dump
    for marca in marcas:
        assert marca not in dump
    assert '"reporter' not in dump

    # O denunciado não fica sabendo de nada: o post, as notificações e a
    # resposta da própria denúncia não carregam nenhum vestígio.
    lido = await get_discussion(_req(), "discussion_da_autora", m["autora"], db)
    notificacoes = await social.list_notifications(_req(), db, m["autora"], org.id)
    tudo = json.dumps([lido.model_dump(), [n.model_dump() for n in notificacoes]], default=str)
    for marca in marcas:
        assert marca not in tudo
    assert notificacoes == []

    # E o denunciado não abre a fila.
    with pytest.raises(HTTPException) as exc:
        await _fila(db, m["autora"], org)
    assert exc.value.status_code == 403


# ---------------------------------------------------------------------------
# Fila: permissões e decisões
# ---------------------------------------------------------------------------


async def test_fila_so_para_admins_e_equipe(db, mundo):
    m, org = mundo, mundo["org"]
    await _denunciar(db, m["leitor"], org, "discussion", "discussion_da_autora")
    caso = (await _fila(db, m["admin"], org)).cases[0]

    for quem in (m["membro"], m["leitor"], m["autora"]):
        with pytest.raises(HTTPException) as exc:
            await _fila(db, quem, org)
        assert exc.value.status_code == 403
        with pytest.raises(HTTPException) as exc:
            await moderacao.act_on_case(_req(), db, quem, org.id, caso.case_uuid, "hide")
        assert exc.value.status_code == 403
        with pytest.raises(HTTPException) as exc:
            await moderacao.open_count(_req(), db, quem, org.id)
        assert exc.value.status_code == 403

    assert (await _fila(db, m["equipe1"], org)).total == 1
    # Configuração da moderação: só admin (Equipe recebe 403).
    with pytest.raises(HTTPException) as exc:
        await moderacao.get_settings(db, m["equipe1"], org.id)
    assert exc.value.status_code == 403

    # A interface sabe quem vê a fila.
    from src.services.communities.membros import get_config

    assert (await get_config(db, m["equipe1"], org.id)).can_moderate is True
    assert (await get_config(db, m["admin"], org.id)).can_moderate is True
    assert (await get_config(db, m["membro"], org.id)).can_moderate is False


async def test_ocultar_e_reversivel_e_registra_quem_e_quando(db, mundo):
    m, org = mundo, mundo["org"]
    await _denunciar(db, m["leitor"], org, "discussion", "discussion_da_autora")
    caso = (await _fila(db, m["equipe1"], org)).cases[0]

    lido = await moderacao.act_on_case(_req(), db, m["equipe1"], org.id, caso.case_uuid, "hide")
    assert lido.status == "hidden"
    assert lido.content_state == "hidden"
    assert lido.decision == "hide"
    assert lido.decided_by.user_uuid == "user_equipe1"
    assert lido.decided_at

    # Oculto, mas não apagado.
    d = (await db.execute(select(Discussion).where(Discussion.discussion_uuid == "discussion_da_autora"))).scalars().first()
    assert d is not None and d.moderation_state == "hidden"
    assert "discussion_da_autora" not in await _uuids_no_espaco(db, m["leitor"])
    with pytest.raises(HTTPException) as exc:
        await get_discussion(_req(), "discussion_da_autora", m["leitor"], db)
    assert exc.value.status_code == 404
    # A autora ainda vê o próprio post (com o estado, para mostrar o aviso).
    assert (await get_discussion(_req(), "discussion_da_autora", m["autora"], db)).moderation_state == "hidden"
    assert "discussion_da_autora" in await _uuids_no_espaco(db, m["autora"])
    # A Equipe abre o post para revisar no contexto.
    await get_discussion(_req(), "discussion_da_autora", m["equipe1"], db)

    # Fila de abertos ficou vazia; o caso está em "ocultos".
    assert (await _fila(db, m["admin"], org)).total == 0
    ocultos = await _fila(db, m["admin"], org, "hidden")
    assert [c.case_uuid for c in ocultos.cases] == [caso.case_uuid]

    # Reexibir.
    lido = await moderacao.act_on_case(_req(), db, m["admin"], org.id, caso.case_uuid, "restore")
    assert lido.status == "dismissed"
    assert lido.content_state is None
    assert lido.decided_by.user_uuid == "user_admin"
    assert "discussion_da_autora" in await _uuids_no_espaco(db, m["leitor"])

    acoes = (await db.execute(select(ModerationAction).order_by(ModerationAction.id))).scalars().all()
    assert [(a.action, a.actor_id) for a in acoes] == [("hide", m["equipe1"].id), ("restore", m["admin"].id)]
    assert all(a.creation_date for a in acoes)


async def test_descartar_fecha_denuncias_e_nova_denuncia_reabre(db, mundo):
    m, org = mundo, mundo["org"]
    await _denunciar(db, m["leitor"], org, "comment", "comment_da_autora")
    caso = (await _fila(db, m["admin"], org)).cases[0]
    lido = await moderacao.act_on_case(_req(), db, m["admin"], org.id, caso.case_uuid, "dismiss")
    assert lido.status == "dismissed" and lido.pending_reports == 0 and lido.total_reports == 1
    assert (await _fila(db, m["admin"], org)).total == 0

    await _denunciar(db, m["terceiro"], org, "comment", "comment_da_autora", "harassment")
    fila = await _fila(db, m["admin"], org)
    assert fila.total == 1 and fila.cases[0].pending_reports == 1
    assert fila.cases[0].reasons == {"harassment": 1}

    with pytest.raises(HTTPException) as exc:
        await moderacao.act_on_case(_req(), db, m["admin"], org.id, caso.case_uuid, "delete")
    assert exc.value.status_code == 422


# ---------------------------------------------------------------------------
# Ocultação automática
# ---------------------------------------------------------------------------


async def test_ocultacao_automatica_no_limiar_padrao(db, mundo):
    m, org = mundo, mundo["org"]
    await _denunciar(db, m["leitor"], org, "discussion", "discussion_da_autora")
    await _denunciar(db, m["terceiro"], org, "discussion", "discussion_da_autora")
    # Repetir não conta como pessoa nova.
    await _denunciar(db, m["terceiro"], org, "discussion", "discussion_da_autora")
    assert "discussion_da_autora" in await _uuids_no_espaco(db, m["membro"])

    await _denunciar(db, m["quarto"], org, "discussion", "discussion_da_autora")
    assert "discussion_da_autora" not in await _uuids_no_espaco(db, m["membro"])
    assert "discussion_da_autora" in await _uuids_no_espaco(db, m["autora"])

    caso = (await _fila(db, m["admin"], org)).cases[0]
    assert caso.auto_hidden is True
    assert caso.content_state == "auto_hidden"
    assert caso.pending_reports == 3
    # Fica até a revisão: descartar devolve ao ar.
    await moderacao.act_on_case(_req(), db, m["admin"], org.id, caso.case_uuid, "dismiss")
    assert "discussion_da_autora" in await _uuids_no_espaco(db, m["membro"])


async def test_limiar_configuravel_e_desligavel(db, mundo):
    m, org = mundo, mundo["org"]
    lido = await moderacao.update_settings(db, m["admin"], org.id, ModerationSettingsUpdate(auto_hide_threshold=1))
    assert lido.auto_hide_threshold == 1
    await _denunciar(db, m["leitor"], org, "comment", "comment_da_autora")
    comentarios = await get_comments_by_discussion(_req(), "discussion_do_leitor", m["terceiro"], db)
    assert comentarios == []
    # A autora do comentário ainda o vê (com o estado).
    proprios = await get_comments_by_discussion(_req(), "discussion_do_leitor", m["autora"], db)
    assert [c.moderation_state for c in proprios] == ["auto_hidden"]

    await moderacao.update_settings(db, m["admin"], org.id, ModerationSettingsUpdate(auto_hide_threshold=0))
    for quem in (m["leitor"], m["terceiro"], m["quarto"]):
        await _denunciar(db, quem, org, "discussion", "discussion_da_autora")
    assert "discussion_da_autora" in await _uuids_no_espaco(db, m["membro"])

    with pytest.raises(HTTPException) as exc:
        await moderacao.update_settings(db, m["admin"], org.id, ModerationSettingsUpdate(auto_hide_threshold=51))
    assert exc.value.status_code == 422


# ---------------------------------------------------------------------------
# Filtro de termos
# ---------------------------------------------------------------------------


async def test_filtro_manda_para_revisao_em_vez_de_recusar(db, mundo, sem_efeitos_externos):
    m, org = mundo, mundo["org"]
    lido = await moderacao.update_settings(
        db, m["admin"], org.id, ModerationSettingsUpdate(filter_terms=["Palavrão", " palavrao ", "", "termo feio"])
    )
    # Normaliza: tira vazios e repetidos (sem diferenciar acento e caixa).
    assert lido.filter_terms == ["Palavrão", "termo feio"]

    criado = await create_discussion(
        _req(), C_GERAL, "Um título", "Isso tem PALAVRAO no meio.", "general", m["leitor"], db
    )
    assert criado.moderation_state == "review"
    assert criado.discussion_uuid not in await _uuids_no_espaco(db, m["membro"])
    assert criado.discussion_uuid in await _uuids_no_espaco(db, m["leitor"])

    caso = (await _fila(db, m["equipe1"], org)).cases[0]
    assert caso.flagged_by_filter is True
    assert caso.filter_term == "Palavrão"
    assert caso.content_state == "review"
    assert caso.pending_reports == 0

    # A Equipe aprova (descarta) e o post vai ao ar.
    await moderacao.act_on_case(_req(), db, m["equipe1"], org.id, caso.case_uuid, "dismiss")
    assert criado.discussion_uuid in await _uuids_no_espaco(db, m["membro"])

    # Comentário também; e palavra inteira (sem falso positivo dentro de outra).
    await moderacao.update_settings(db, m["admin"], org.id, ModerationSettingsUpdate(filter_terms=["ass"]))
    limpo = await create_comment(_req(), "discussion_da_autora", "Assim seja, amém.", m["leitor"], db)
    assert limpo.moderation_state is None
    sujo = await create_comment(_req(), "discussion_da_autora", "Que ass.", m["leitor"], db)
    assert sujo.moderation_state == "review"
    vistos = await get_comments_by_discussion(_req(), "discussion_da_autora", m["membro"], db)
    assert [c.comment_uuid for c in vistos] == [limpo.comment_uuid]
    # A Equipe vê o comentário em revisão no contexto.
    da_equipe = await get_comments_by_discussion(_req(), "discussion_da_autora", m["equipe1"], db)
    assert {c.comment_uuid for c in da_equipe} == {limpo.comment_uuid, sujo.comment_uuid}


async def test_conteudo_em_revisao_nao_notifica_mencao(db, mundo, sem_efeitos_externos):
    m, org = mundo, mundo["org"]
    await moderacao.update_settings(db, m["admin"], org.id, ModerationSettingsUpdate(filter_terms=["proibido"]))
    with patch("src.services.communities.social.user_can_read_community", new=AsyncMock(return_value=True)):
        await create_discussion(_req(), C_GERAL, "Oi", "@terceiro isso é proibido", "general", m["leitor"], db)
    assert (await db.execute(select(CommunityNotification))).scalars().all() == []


# ---------------------------------------------------------------------------
# Bloquear
# ---------------------------------------------------------------------------


async def test_bloqueio_esconde_posts_e_comentarios_de_quem_bloqueou(db, mundo):
    m, org = mundo, mundo["org"]
    assert "discussion_da_autora" in await _uuids_no_espaco(db, m["leitor"])

    estado = await bloqueios.block_person(db, m["leitor"], org.id, "user_autora")
    assert estado.blocked is True
    # Idempotente.
    await bloqueios.block_person(db, m["leitor"], org.id, "user_autora")
    assert len((await db.execute(select(UserBlock))).scalars().all()) == 1

    # Some no espaço, na leitura direta e nos comentários.
    assert "discussion_da_autora" not in await _uuids_no_espaco(db, m["leitor"])
    with pytest.raises(HTTPException) as exc:
        await get_discussion(_req(), "discussion_da_autora", m["leitor"], db)
    assert exc.value.status_code == 404
    comentarios = await get_comments_by_discussion(_req(), "discussion_do_leitor", m["leitor"], db)
    assert all(c.author_id != m["autora"].id for c in comentarios)
    # A contagem de comentários da lista também não conta o bloqueado.
    lista = await get_discussions_by_community(_req(), C_GERAL, m["leitor"], db)
    assert {d.discussion_uuid: d.comment_count for d in lista}["discussion_do_leitor"] == 0

    # Para os outros, nada muda.
    assert "discussion_da_autora" in await _uuids_no_espaco(db, m["terceiro"])
    assert len(await get_comments_by_discussion(_req(), "discussion_do_leitor", m["terceiro"], db)) == 1

    # Lista "Pessoas bloqueadas" e desbloquear.
    lista_bloq = await bloqueios.list_blocked(db, m["leitor"], org.id)
    assert [p.user_uuid for p in lista_bloq] == ["user_autora"]
    assert "email" not in lista_bloq[0].model_dump()
    await bloqueios.unblock_person(db, m["leitor"], org.id, "user_autora")
    assert await bloqueios.list_blocked(db, m["leitor"], org.id) == []
    assert "discussion_da_autora" in await _uuids_no_espaco(db, m["leitor"])

    with pytest.raises(HTTPException) as exc:
        await bloqueios.block_person(db, m["leitor"], org.id, "user_leitor")
    assert exc.value.status_code == 422


async def test_bloqueio_na_pagina_pessoas_feed_e_seguir(db, mundo):
    m, org = mundo, mundo["org"]
    for u in (m["autora"], m["leitor"]):
        await _ligar(db, u, org)
    await social.follow_person(db, m["leitor"], org.id, "user_autora")
    await social.follow_person(db, m["autora"], org.id, "user_leitor")
    feed = await social.get_following_feed(_req(), db, m["leitor"], org.id)
    assert [d["discussion_uuid"] for d in feed] == ["discussion_da_autora"]

    await bloqueios.block_person(db, m["leitor"], org.id, "user_autora")

    # Bloquear desfaz o seguir nos dois sentidos.
    assert (await db.execute(select(UserFollow))).scalars().all() == []
    assert await social.get_following_feed(_req(), db, m["leitor"], org.id) == []

    # Pessoas: um some para o outro, nos dois sentidos (silencioso: igual a
    # perfil desligado para quem foi bloqueado).
    assert "user_autora" not in [p.user_uuid for p in await social.list_people(db, m["leitor"], org.id)]
    assert "user_leitor" not in [p.user_uuid for p in await social.list_people(db, m["autora"], org.id)]
    for quem, alvo in ((m["leitor"], "user_autora"), (m["autora"], "user_leitor")):
        with pytest.raises(HTTPException) as exc:
            await social.get_person(db, quem, org.id, alvo)
        assert exc.value.status_code == 404
        # E ninguém segue ninguém.
        with pytest.raises(HTTPException) as exc:
            await social.follow_person(db, quem, org.id, alvo)
        assert exc.value.status_code == 404

    # Terceiros continuam vendo os dois.
    vistos = {p.user_uuid for p in await social.list_people(db, m["terceiro"], org.id)}
    assert {"user_autora", "user_leitor"} <= vistos


async def test_bloqueado_nao_gera_notificacao_nem_menciona(db, mundo, sem_efeitos_externos):
    m, org = mundo, mundo["org"]
    for u in (m["autora"], m["leitor"], m["terceiro"]):
        await _ligar(db, u, org)

    # A autora bloqueia o leitor.
    await bloqueios.block_person(db, m["autora"], org.id, "user_leitor")

    # O leitor não encontra a autora para mencionar.
    candidatos = await social.mention_candidates(_req(), db, m["leitor"], C_GERAL, "")
    assert "user_autora" not in [c.user_uuid for c in candidatos]
    assert "user_terceiro" in [c.user_uuid for c in candidatos]

    # Mesmo escrevendo @autora, ela não recebe nada; o terceiro recebe.
    with patch("src.services.communities.social.user_can_read_community", new=AsyncMock(return_value=True)):
        await create_discussion(_req(), C_GERAL, "Oi", "Olá @autora e @terceiro", "general", m["leitor"], db)
        await create_comment(_req(), "discussion_do_leitor", "@autora veja", m["leitor"], db)
    notificados = sorted(n.user_id for n in (await db.execute(select(CommunityNotification))).scalars().all())
    assert notificados == [m["terceiro"].id]
    assert await social.list_notifications(_req(), db, m["autora"], org.id) == []


async def test_mencao_antiga_de_quem_bloqueei_some_da_lista(db, mundo, sem_efeitos_externos):
    m, org = mundo, mundo["org"]
    with patch("src.services.communities.social.user_can_read_community", new=AsyncMock(return_value=True)):
        await create_discussion(_req(), C_GERAL, "Oi", "Olá @autora", "general", m["leitor"], db)
    assert len(await social.list_notifications(_req(), db, m["autora"], org.id)) == 1
    await bloqueios.block_person(db, m["autora"], org.id, "user_leitor")
    assert await social.list_notifications(_req(), db, m["autora"], org.id) == []
    assert await social.unread_count(_req(), db, m["autora"], org.id) == 0


# ---------------------------------------------------------------------------
# Contato publicado
# ---------------------------------------------------------------------------


async def test_contato_publicado_configuravel(db, mundo):
    m, org = mundo, mundo["org"]
    assert (await moderacao.get_contact(db, org.id)).email is None
    with pytest.raises(HTTPException) as exc:
        await moderacao.update_settings(db, m["admin"], org.id, ModerationSettingsUpdate(contact_email="sem-arroba"))
    assert exc.value.status_code == 422
    lido = await moderacao.update_settings(
        db, m["admin"], org.id, ModerationSettingsUpdate(contact_email=" moderacao@example.org ")
    )
    assert lido.contact_email == "moderacao@example.org"
    assert (await moderacao.get_contact(db, org.id)).email == "moderacao@example.org"
    with pytest.raises(HTTPException) as exc:
        await moderacao.get_contact(db, 999)
    assert exc.value.status_code == 404


def test_rotas_montadas_em_social():
    from src.router import v1_router

    def caminhos(nome, **params):
        out = set()
        for r in v1_router.routes:
            try:
                out.add(str(r.url_path_for(nome, **params)))
            except Exception:
                continue
        return out

    esperado = {
        ("api_report", ()): "/api/v1/social/denuncias",
        ("api_list_blocked", ()): "/api/v1/social/bloqueios",
        ("api_block", (("user_uuid", "x"),)): "/api/v1/social/bloqueios/x",
        ("api_unblock", (("user_uuid", "x"),)): "/api/v1/social/bloqueios/x",
        ("api_queue", ()): "/api/v1/social/moderacao/fila",
        ("api_queue_count", ()): "/api/v1/social/moderacao/pendentes",
        ("api_case_action", (("case_uuid", "x"),)): "/api/v1/social/moderacao/casos/x",
        ("api_person_action", (("case_uuid", "x"),)): "/api/v1/social/moderacao/casos/x/pessoa",
        ("api_get_moderation_settings", ()): "/api/v1/social/moderacao/config",
        ("api_update_moderation_settings", ()): "/api/v1/social/moderacao/config",
        ("api_moderation_contact", ()): "/api/v1/social/moderacao/contato",
    }
    for (nome, params), caminho in esperado.items():
        assert caminhos(nome, **dict(params)) == {caminho}, nome


# ---------------------------------------------------------------------------
# Ajustes aprovados da N53 (11/12/2026)
# ---------------------------------------------------------------------------


def _quando(texto):
    from datetime import timezone

    d = datetime.fromisoformat(texto)
    return d.astimezone(timezone.utc).replace(tzinfo=None) if d.tzinfo else d


async def test_so_moderadores_marcados_e_admins_moderam(db, mundo, other_org):
    """Quem modera é o grupo de moderadores escolhido pelo admin, não o grupo
    de autores do blog."""
    from src.services.communities.membros import get_config

    m, org = mundo, mundo["org"]
    await _denunciar(db, m["leitor"], org, "discussion", "discussion_da_autora")

    with pytest.raises(HTTPException) as exc:
        await _fila(db, m["escritor"], org)
    assert exc.value.status_code == 403
    assert (await get_config(db, m["escritor"], org.id)).can_moderate is False
    assert (await get_config(db, m["escritor"], org.id)).is_author is True
    assert (await _fila(db, m["equipe1"], org)).total == 1

    lido = await moderacao.get_settings(db, m["admin"], org.id)
    assert lido.moderators_usergroup.usergroup_uuid == "usergroup_moderacao"
    assert lido.moderators_usergroup.name == "Moderação"

    # O admin troca o grupo: quem saiu perde o acesso, quem entrou ganha.
    lido = await moderacao.update_settings(
        db, m["admin"], org.id, ModerationSettingsUpdate(moderators_usergroup_uuid="usergroup_equipe")
    )
    assert lido.moderators_usergroup.usergroup_uuid == "usergroup_equipe"
    assert (await _fila(db, m["escritor"], org)).total == 1
    with pytest.raises(HTTPException) as exc:
        await _fila(db, m["equipe1"], org)
    assert exc.value.status_code == 403

    # Vazio = só admins moderam.
    lido = await moderacao.update_settings(db, m["admin"], org.id, ModerationSettingsUpdate(moderators_usergroup_uuid=""))
    assert lido.moderators_usergroup is None
    with pytest.raises(HTTPException):
        await _fila(db, m["escritor"], org)
    assert (await _fila(db, m["admin"], org)).total == 1

    # Grupo de outra org ou inexistente: recusado.
    db.add(UserGroup(id=3, org_id=other_org.id, name="Outra", description="",
                     usergroup_uuid="usergroup_outra", creation_date=_now(), update_date=_now()))
    await db.commit()
    for uuid in ("usergroup_outra", "usergroup_nao_existe"):
        with pytest.raises(HTTPException) as exc:
            await moderacao.update_settings(db, m["admin"], org.id, ModerationSettingsUpdate(moderators_usergroup_uuid=uuid))
        assert exc.value.status_code == 422
    # Só admin escolhe quem modera.
    with pytest.raises(HTTPException) as exc:
        await moderacao.update_settings(
            db, m["equipe1"], org.id, ModerationSettingsUpdate(moderators_usergroup_uuid="usergroup_moderacao")
        )
    assert exc.value.status_code == 403


async def test_motivos_de_comunidade_crista(db, mundo):
    """A1: golpe, proselitismo, desrespeito, ameaça, risco de se machucar e
    abuso de menores, além dos motivos de antes."""
    m, org = mundo, mundo["org"]
    novos = ("scam", "proselytism", "disrespect", "threat", "self_harm", "child_safety")
    quem = [m["leitor"], m["terceiro"], m["quarto"], m["membro"], m["equipe1"], m["escritor"]]
    for motivo, pessoa in zip(novos, quem):
        await moderacao.update_settings(db, m["admin"], org.id, ModerationSettingsUpdate(auto_hide_threshold=0))
        assert (await _denunciar(db, pessoa, org, "comment", "comment_da_autora", motivo)).received is True
    fila = await _fila(db, m["admin"], org)
    assert fila.cases[0].reasons == {motivo: 1 for motivo in novos}


async def test_casos_graves_no_topo_com_prazo(db, mundo):
    """A2: menores, risco de se machucar e ameaça vão para o topo da fila.
    Meta de análise: 24 h para graves, 72 h para os demais."""
    m, org = mundo, mundo["org"]
    await _denunciar(db, m["leitor"], org, "discussion", "discussion_da_autora", "spam")
    await _denunciar(db, m["terceiro"], org, "comment", "comment_da_autora", "self_harm")

    fila = await _fila(db, m["equipe1"], org)
    assert [c.target_type for c in fila.cases] == ["comment", "discussion"]
    grave, comum = fila.cases
    assert grave.severe is True and comum.severe is False
    assert grave.overdue is False and comum.overdue is False

    datas = {
        r.target_type: _quando(r.creation_date)
        for r in (await db.execute(select(ContentReport))).scalars().all()
    }
    assert _quando(grave.due_at) - datas["comment"] == timedelta(hours=24)
    assert _quando(comum.due_at) - datas["discussion"] == timedelta(hours=72)

    # Denúncia comum antiga (4 dias): passou do prazo.
    rep = (await db.execute(select(ContentReport).where(ContentReport.target_type == "discussion"))).scalars().first()
    rep.creation_date = str(datetime.now() - timedelta(days=4))
    db.add(rep)
    await db.commit()
    comum = [c for c in (await _fila(db, m["admin"], org)).cases if c.target_type == "discussion"][0]
    assert comum.overdue is True
    # Grave continua no topo, mesmo mais novo.
    assert (await _fila(db, m["admin"], org)).cases[0].severe is True


async def test_bloqueado_nao_comenta_nem_reage_nos_posts_de_quem_bloqueou(db, mundo, sem_efeitos_externos):
    """A3: quem foi bloqueado continua lendo os posts do espaço, mas não
    comenta nem reage no que é de quem o bloqueou."""
    from src.services.communities.comment_votes import upvote_comment
    from src.services.communities.reactions import toggle_reaction
    from src.services.communities.votes import upvote_discussion

    m, org = mundo, mundo["org"]
    await bloqueios.block_person(db, m["autora"], org.id, "user_leitor")

    # Continua lendo (o espaço é coletivo).
    await get_discussion(_req(), "discussion_da_autora", m["leitor"], db)

    tentativas = [
        lambda: create_comment(_req(), "discussion_da_autora", "Oi", m["leitor"], db),
        lambda: upvote_discussion(_req(), "discussion_da_autora", m["leitor"], db),
        lambda: toggle_reaction(_req(), "discussion_da_autora", "👍", m["leitor"], db),
        lambda: social.toggle_discussion_faith_reaction(_req(), db, m["leitor"], "discussion_da_autora", "amem"),
        # Comentário da autora no post do próprio leitor.
        lambda: social.toggle_comment_faith_reaction(_req(), db, m["leitor"], "comment_da_autora", "amem"),
        lambda: upvote_comment(_req(), "comment_da_autora", m["leitor"], db),
    ]
    for tentar in tentativas:
        with pytest.raises(HTTPException) as exc:
            await tentar()
        assert exc.value.status_code == 403
        assert exc.value.detail["code"] == "INTERACTION_UNAVAILABLE"

    # Quem não foi bloqueado segue normal.
    await create_comment(_req(), "discussion_da_autora", "Amém", m["terceiro"], db)
    assert (await social.toggle_discussion_faith_reaction(
        _req(), db, m["terceiro"], "discussion_da_autora", "amem"
    ))["reacted"] is True
    # Desbloqueou: volta a poder comentar.
    await bloqueios.unblock_person(db, m["autora"], org.id, "user_leitor")
    await create_comment(_req(), "discussion_da_autora", "Oi", m["leitor"], db)


async def test_contas_novas_nao_contam_para_ocultacao_automatica(db, mundo, user_role):
    """A4: denúncias de contas com menos de 24 h entram na fila, mas não tiram
    o item do ar."""
    m, org = mundo, mundo["org"]
    novas = [
        await _user(db, org, id=20 + i, username=f"nova{i}", role_id=user_role.id, criado_em=_now())
        for i in range(3)
    ]
    for pessoa in novas:
        await _denunciar(db, pessoa, org, "discussion", "discussion_da_autora")
    assert "discussion_da_autora" in await _uuids_no_espaco(db, m["membro"])
    caso = (await _fila(db, m["admin"], org)).cases[0]
    assert caso.pending_reports == 3 and caso.auto_hidden is False

    # Contas antigas contam normalmente.
    await _denunciar(db, m["leitor"], org, "discussion", "discussion_da_autora")
    await _denunciar(db, m["terceiro"], org, "discussion", "discussion_da_autora")
    assert "discussion_da_autora" in await _uuids_no_espaco(db, m["membro"])
    await _denunciar(db, m["quarto"], org, "discussion", "discussion_da_autora")
    assert "discussion_da_autora" not in await _uuids_no_espaco(db, m["membro"])


async def test_item_mantido_pela_equipe_nao_sai_do_ar_de_novo(db, mundo, user_role):
    """A4: depois que a Equipe mantém um item, novas denúncias só o colocam na
    fila, sem tirá-lo do ar."""
    m, org = mundo, mundo["org"]
    for quem in (m["leitor"], m["terceiro"], m["quarto"]):
        await _denunciar(db, quem, org, "discussion", "discussion_da_autora")
    assert "discussion_da_autora" not in await _uuids_no_espaco(db, m["membro"])
    caso = (await _fila(db, m["admin"], org)).cases[0]
    await moderacao.act_on_case(_req(), db, m["equipe1"], org.id, caso.case_uuid, "dismiss")
    assert "discussion_da_autora" in await _uuids_no_espaco(db, m["membro"])

    outras = [
        await _user(db, org, id=30 + i, username=f"outra{i}", role_id=user_role.id) for i in range(3)
    ]
    for pessoa in outras:
        await _denunciar(db, pessoa, org, "discussion", "discussion_da_autora")
    assert "discussion_da_autora" in await _uuids_no_espaco(db, m["membro"])
    caso = (await _fila(db, m["admin"], org)).cases[0]
    assert caso.status == "open" and caso.pending_reports == 3
    assert caso.content_state is None and caso.auto_hidden is False


async def test_aviso_e_remocao_da_comunidade(db, mundo):
    """A6 (mínimo): admin ou moderador avisa a pessoa ou a remove da
    comunidade. Tudo fica registrado (quem e quando)."""
    m, org = mundo, mundo["org"]
    await _denunciar(db, m["leitor"], org, "discussion", "discussion_da_autora", "scam")
    caso = (await _fila(db, m["equipe1"], org)).cases[0]

    # Membro comum não age sobre ninguém.
    with pytest.raises(HTTPException) as exc:
        await moderacao.act_on_person(_req(), db, m["leitor"], org.id, caso.case_uuid, "warn")
    assert exc.value.status_code == 403
    with pytest.raises(HTTPException) as exc:
        await moderacao.act_on_person(_req(), db, m["equipe1"], org.id, caso.case_uuid, "ban")
    assert exc.value.status_code == 422

    # Aviso: notificação para a pessoa, sem dizer quem moderou nem quem denunciou.
    await moderacao.act_on_person(_req(), db, m["equipe1"], org.id, caso.case_uuid, "warn")
    avisos = await social.list_notifications(_req(), db, m["autora"], org.id)
    assert [n.kind for n in avisos] == ["moderation_warning"]
    assert avisos[0].actor is None

    # Remoção da comunidade.
    await moderacao.act_on_person(_req(), db, m["equipe1"], org.id, caso.case_uuid, "remove")
    membro = (await db.execute(
        select(UserOrganization).where(UserOrganization.user_id == m["autora"].id, UserOrganization.org_id == org.id)
    )).scalars().first()
    assert membro is None
    with pytest.raises(HTTPException) as exc:
        await social.list_people(db, m["autora"], org.id)
    assert exc.value.status_code in (401, 403)

    acoes = (await db.execute(select(ModerationAction).order_by(ModerationAction.id))).scalars().all()
    assert [(a.action, a.actor_id) for a in acoes] == [("warn", m["equipe1"].id), ("remove_member", m["equipe1"].id)]
    assert all(a.creation_date for a in acoes)


async def test_sancao_nao_vale_para_admin_moderador_nem_para_si(db, mundo):
    m, org = mundo, mundo["org"]
    post_admin = await _discussion(db, m["geral"], m["admin"].id, uuid="discussion_do_admin")
    post_mod = await _discussion(db, m["geral"], m["equipe1"].id, uuid="discussion_da_equipe")
    await _denunciar(db, m["leitor"], org, "discussion", post_admin.discussion_uuid)
    await _denunciar(db, m["leitor"], org, "discussion", post_mod.discussion_uuid)
    casos = {c.discussion_uuid: c.case_uuid for c in (await _fila(db, m["admin"], org)).cases}

    for acao in ("warn", "remove"):
        # Moderador não sanciona admin nem outro moderador (nem a si mesmo).
        for alvo in ("discussion_do_admin", "discussion_da_equipe"):
            with pytest.raises(HTTPException) as exc:
                await moderacao.act_on_person(_req(), db, m["equipe1"], org.id, casos[alvo], acao)
            assert exc.value.status_code in (403, 422)
        # Admin também não remove nem avisa outro admin por aqui.
        with pytest.raises(HTTPException) as exc:
            await moderacao.act_on_person(_req(), db, m["admin"], org.id, casos["discussion_do_admin"], acao)
        assert exc.value.status_code in (403, 422)
    assert (await db.execute(select(ModerationAction))).scalars().all() == []


async def test_caso_grave_guarda_evidencia_mesmo_se_apagado(db, mundo, sem_efeitos_externos):
    """A7: em casos graves o conteúdo é retido no momento da denúncia e não
    some quando o autor edita ou apaga. Casos comuns continuam indo embora
    junto com o item."""
    from src.services.communities.comments import delete_comment

    m, org = mundo, mundo["org"]
    await _denunciar(db, m["leitor"], org, "comment", "comment_da_autora", "child_safety", "pediu foto")
    await _denunciar(db, m["leitor"], org, "discussion", "discussion_da_autora", "spam")

    grave = (await db.execute(select(ModerationCase).where(ModerationCase.target_type == "comment"))).scalars().first()
    assert grave.evidence["content"] == "Um comentário"
    assert grave.evidence["author_user_uuid"] == "user_autora"
    assert grave.evidence["reports"] == [{"reason": "child_safety", "details": "pediu foto",
                                          "creation_date": grave.evidence["reports"][0]["creation_date"]}]
    # Sem identificar quem denunciou.
    assert "user_leitor" not in json.dumps(grave.evidence)

    await delete_comment(_req(), "comment_da_autora", m["autora"], db)
    grave = (await db.execute(select(ModerationCase).where(ModerationCase.target_type == "comment"))).scalars().first()
    assert grave is not None and grave.evidence["content"] == "Um comentário"
    assert len((await db.execute(select(ContentReport).where(ContentReport.case_id == grave.id))).scalars().all()) == 1

    comum = (await db.execute(select(ModerationCase).where(ModerationCase.target_type == "discussion"))).scalars().first()
    assert comum.evidence is None
