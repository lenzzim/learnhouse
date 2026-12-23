"""Ferramentas MCP de escrita: publicar, agendar, editar, avisos e imagens (N58, parte 2, Task 7).

Cada teste conecta um assistente de verdade (OAuth completo) e chama a ferramenta pelo cliente
MCP do SDK. A configuração compartilhada fica em ``mcp_apoio``.
"""

import base64
import io
import re
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

import pytest
from sqlmodel import select

from src.db.communities.communities import Community
from src.db.communities.discussions import Discussion
from src.db.communities.programados import ScheduledPost
from src.db.mcp import McpAction, ScheduledPostImage
from src.db.notes import Note, NoteAttachment
from src.db.roles import Role, RoleTypeEnum
from src.db.user_organizations import UserOrganization
from src.db.users import User
from src.services.communities import publicador
from src.services.mcp import imagens
from src.tests.services.mcp_apoio import (  # noqa: F401  (fixtures)
    adulto,
    aplicacao,
    chamar,
    fabrica,
    texto,
)

PUBLICAR = ["posts.publicar"]
TRES = ["caderno.ler", "posts.meus", "posts.publicar"]
TUDO = TRES + ["avisos.publicar"]  # "avisos.publicar" só é oferecido a líderes
_BRASILIA = ZoneInfo("America/Sao_Paulo")


def _agora() -> str:
    return str(datetime.now())


def _png(cor=(200, 30, 30)) -> bytes:
    from PIL import Image

    saida = io.BytesIO()
    Image.new("RGB", (4, 4), cor).save(saida, format="PNG")
    return saida.getvalue()


def _b64(dados: bytes) -> str:
    return base64.b64encode(dados).decode()


def _quando(dias: int = 2) -> str:
    return (datetime.now(_BRASILIA) + timedelta(days=dias)).strftime("%Y-%m-%dT%H:%M")


def _doc(conteudo: str) -> str:
    return '{"type":"doc","content":[{"type":"paragraph","content":[{"type":"text","text":"%s"}]}]}' % conteudo


@pytest.fixture(autouse=True)
def sem_efeitos_externos():
    with patch("src.services.communities.discussions.track", new_callable=AsyncMock), \
         patch("src.services.communities.discussions.dispatch_webhooks", new_callable=AsyncMock), \
         patch("src.services.communities.visibility.track", new_callable=AsyncMock), \
         patch("src.services.communities.visibility.dispatch_webhooks", new_callable=AsyncMock):
        yield


@pytest.fixture(autouse=True)
def armazenamento():
    """Arquivos de imagem em memória (nada em disco)."""
    arquivos: dict[str, bytes] = {}

    async def guardar(chave, dados):
        arquivos[chave] = dados

    async def ler(chave):
        return arquivos[chave]

    async def remover(chave):
        arquivos.pop(chave, None)

    with patch("src.services.notes.attachments.store_bytes", new=guardar), \
         patch("src.services.notes.attachments.load_bytes", new=ler), \
         patch("src.services.notes.attachments.remove_bytes", new=remover):
        yield arquivos


async def _espaco(db, org_id, uuid="community_geral", nome="Geral"):
    c = Community(
        org_id=org_id, name=nome, description="", public=True, thumbnail_image="",
        community_uuid=uuid, moderation_words=[], creation_date="2026-11-01", update_date="2026-11-01",
    )
    db.add(c)
    await db.commit()
    await db.refresh(c)
    return c


async def _post(db, espaco, autor_id, uuid, *, edits=0):
    d = Discussion(
        community_id=espaco.id, org_id=espaco.org_id, author_id=autor_id, discussion_uuid=uuid,
        title="Antigo", content=_doc("texto antigo"), label="general", edit_count=edits,
        creation_date="2026-12-20 09:00:00", update_date="2026-12-20 09:00:00",
    )
    db.add(d)
    await db.commit()
    return d


async def _nota(db, user_id, org_id, uuid, *, kind="note"):
    n = Note(
        note_uuid=uuid, user_id=user_id, org_id=org_id, title="Minha nota", content_json=_doc("corpo da nota"),
        content_text="corpo da nota", kind=kind, created_at="2026-12-21T10:00:00Z",
        updated_at="2026-12-21T10:00:00Z", created_day="2026-12-21", day="2026-12-21",
    )
    db.add(n)
    await db.commit()
    return n


async def _preparar(db, org, user):
    await adulto(db, user, org)
    return await _espaco(db, org.id)


async def _acoes(db) -> list[str]:
    return sorted(a.action for a in (await db.exec(select(McpAction))).all())


async def _lider(db, org, user):
    db.add(Role(id=2, name="Maintainer", org_id=org.id, role_type=RoleTypeEnum.TYPE_ORGANIZATION,
                role_uuid="role_maint", rights={}, creation_date=_agora(), update_date=_agora()))
    await db.commit()
    vinculo = (await db.exec(select(UserOrganization).where(UserOrganization.user_id == user.id))).one()
    vinculo.role_id = 2
    db.add(vinculo)
    await db.commit()


# -- publicar ------------------------------------------------------------------


async def test_ferramentas_de_escrita_estao_registradas(aplicacao, db, org, regular_user):
    from src.tests.services.mcp_apoio import cliente_mcp, conectar

    await adulto(db, regular_user, org)
    token = await conectar(aplicacao, org, TRES)
    async with cliente_mcp(aplicacao, token) as sessao:
        nomes = {f.name for f in (await sessao.list_tools()).tools}
    assert {
        "espacos_onde_posso_publicar", "publicar_post", "publicar_nota_do_caderno", "editar_programado",
        "cancelar_programado", "anexar_imagem", "editar_post", "publicar_aviso",
    } <= nomes


async def test_espacos_onde_posso_publicar(aplicacao, db, org, regular_user):
    await _preparar(db, org, regular_user)
    r = await chamar(aplicacao, org, PUBLICAR, "espacos_onde_posso_publicar")
    assert not r.is_error, texto(r)
    assert r.structured_content["result"] == [{"espaco": "community_geral", "nome": "Geral", "posso_aviso": False}]


async def test_publicar_agora_e_programado(aplicacao, db, org, regular_user):
    await _preparar(db, org, regular_user)
    agora = await chamar(aplicacao, org, PUBLICAR, "publicar_post",
                         {"espaco": "community_geral", "titulo": "Bom dia", "texto": "Texto **forte**"})
    assert not agora.is_error, texto(agora)
    saida = agora.structured_content
    assert saida["status"] == "publicado" and saida["post"].startswith("discussion_")
    assert saida["url"] == f"https://exemplo.test/community/geral/discussion/{saida['post'].removeprefix('discussion_')}"
    d = (await db.exec(select(Discussion).where(Discussion.discussion_uuid == saida["post"]))).one()
    assert d.author_id == regular_user.id and d.title == "Bom dia" and '"bold"' in d.content
    sp = (await db.exec(select(ScheduledPost).where(ScheduledPost.scheduled_uuid == saida["programado"]))).one()
    assert sp.created_via == "mcp" and sp.connection_id is not None

    quando = _quando()
    futuro = await chamar(aplicacao, org, PUBLICAR, "publicar_post",
                          {"espaco": "community_geral", "titulo": "Depois", "texto": "Mais tarde", "quando": quando})
    assert not futuro.is_error, texto(futuro)
    assert futuro.structured_content["status"] == "pendente"
    assert futuro.structured_content["quando_local"] == quando
    assert "post" not in futuro.structured_content and "url" not in futuro.structured_content
    assert (await db.exec(select(Discussion).where(Discussion.title == "Depois"))).first() is None


async def test_imagem_escrita_no_texto_avisa_e_o_post_sai(aplicacao, db, org, regular_user):
    from src.services.mcp.ferramentas_escrita import MSG_IMAGEM_NO_TEXTO
    await _preparar(db, org, regular_user)
    r = await chamar(aplicacao, org, PUBLICAR, "publicar_post", {
        "espaco": "community_geral", "titulo": "Com foto",
        "texto": "Olha só\n\n![foto](https://exemplo.test/foto.png)"})
    assert not r.is_error, texto(r)
    assert r.structured_content["status"] == "publicado"
    assert r.structured_content["aviso"] == MSG_IMAGEM_NO_TEXTO
    d = (await db.exec(select(Discussion).where(Discussion.discussion_uuid == r.structured_content["post"]))).one()
    assert '"image"' not in d.content

    sem = await chamar(aplicacao, org, PUBLICAR, "publicar_post", {
        "espaco": "community_geral", "titulo": "Sem foto", "texto": "Só texto"})
    assert "aviso" not in sem.structured_content


async def test_publicar_recusa_em_portugues(aplicacao, db, org, regular_user):
    await _preparar(db, org, regular_user)
    r = await chamar(aplicacao, org, PUBLICAR, "publicar_post",
                     {"espaco": "community_geral", "titulo": "x", "texto": "y", "quando": "2020-01-01T10:00"})
    assert r.is_error and texto(r) == "Agende com pelo menos 5 minutos de antecedência"
    r = await chamar(aplicacao, org, PUBLICAR, "publicar_post",
                     {"espaco": "community_inexistente", "titulo": "x", "texto": "y"})
    assert r.is_error and texto(r) == "Espaço não encontrado"
    r = await chamar(aplicacao, org, PUBLICAR, "publicar_post",
                     {"espaco": "community_geral", "titulo": "x", "texto": "a" * 50_001})
    assert r.is_error and texto(r) == "Texto longo demais"


async def test_publicar_nota_exige_area_do_caderno(aplicacao, db, org, regular_user):
    await _preparar(db, org, regular_user)
    await _nota(db, regular_user.id, org.id, "note_a")
    r = await chamar(aplicacao, org, PUBLICAR, "publicar_nota_do_caderno",
                     {"nota": "note_a", "espaco": "community_geral"})
    assert r.is_error
    assert "Ler o Caderno" in texto(r)
    assert (await db.exec(select(ScheduledPost))).all() == []

    ok = await chamar(aplicacao, org, PUBLICAR + ["caderno.ler"], "publicar_nota_do_caderno",
                      {"nota": "note_a", "espaco": "community_geral"})
    assert not ok.is_error, texto(ok)
    assert ok.structured_content["status"] == "publicado"
    assert "corpo da nota" not in str(ok.structured_content)


async def test_nota_de_outra_pessoa_ou_na_lixeira_nao_encontrada(aplicacao, db, org, regular_user):
    await _preparar(db, org, regular_user)
    outra = User(id=50, username="outra", first_name="O", last_name="P", email="outra@exemplo.test",
                 password="x", user_uuid="user_outra", creation_date=_agora(), update_date=_agora())
    db.add(outra)
    await db.commit()
    await _nota(db, 50, org.id, "note_alheia")
    lixo = await _nota(db, regular_user.id, org.id, "note_lixo")
    lixo.deleted_at = "2026-12-20T00:00:00Z"
    db.add(lixo)
    await db.commit()
    for nota in ("note_alheia", "note_lixo", "note_nenhuma"):
        r = await chamar(aplicacao, org, PUBLICAR + ["caderno.ler"], "publicar_nota_do_caderno",
                         {"nota": nota, "espaco": "community_geral"})
        assert r.is_error and texto(r) == "Nota não encontrada"


async def test_editar_programado_de_nota_vira_texto_e_avisa(aplicacao, db, org, regular_user):
    await _preparar(db, org, regular_user)
    await _nota(db, regular_user.id, org.id, "note_a")
    agendado = await chamar(aplicacao, org, PUBLICAR + ["caderno.ler"], "publicar_nota_do_caderno",
                            {"nota": "note_a", "espaco": "community_geral", "quando": _quando()})
    uuid = agendado.structured_content["programado"]
    assert (await db.exec(select(ScheduledPost))).one().source == "nota"

    r = await chamar(aplicacao, org, PUBLICAR, "editar_programado", {"programado": uuid, "texto": "Texto revisado"})
    assert not r.is_error, texto(r)
    assert r.structured_content["aviso"] == (
        "Este programado deixou de acompanhar a nota e vai sair com o texto revisado."
    )
    sp = (await db.exec(select(ScheduledPost))).one()
    await db.refresh(sp)
    assert sp.source == "texto" and sp.note_id is None and "Texto revisado" in sp.content

    # De novo, num programado que já era texto: sem aviso.
    r2 = await chamar(aplicacao, org, PUBLICAR, "editar_programado", {"programado": uuid, "titulo": "Novo título"})
    assert not r2.is_error and "aviso" not in r2.structured_content and r2.structured_content["titulo"] == "Novo título"


async def test_editar_e_cancelar_programado(aplicacao, db, org, regular_user):
    await _preparar(db, org, regular_user)
    criado = await chamar(aplicacao, org, PUBLICAR, "publicar_post",
                          {"espaco": "community_geral", "titulo": "A", "texto": "b", "quando": _quando()})
    uuid = criado.structured_content["programado"]
    nada = await chamar(aplicacao, org, PUBLICAR, "editar_programado", {"programado": uuid})
    assert nada.is_error and texto(nada) == "Informe o que mudar: título, texto ou imagem."
    novo = _quando(3)
    r = await chamar(aplicacao, org, PUBLICAR, "editar_programado", {"programado": uuid, "quando": novo})
    assert r.structured_content["quando_local"] == novo
    c = await chamar(aplicacao, org, PUBLICAR, "cancelar_programado", {"programado": uuid})
    assert c.structured_content == {"programado": uuid, "status": "cancelado"}
    de_novo = await chamar(aplicacao, org, PUBLICAR, "cancelar_programado", {"programado": uuid})
    assert de_novo.is_error and texto(de_novo) == "Só dá para cancelar um agendamento pendente"
    inexistente = await chamar(aplicacao, org, PUBLICAR, "cancelar_programado", {"programado": "scheduled_nada"})
    assert inexistente.is_error and texto(inexistente) == "Agendamento não encontrado"


# -- editar post ---------------------------------------------------------------


async def test_editar_post_texto_e_imagem_conta_uma_edicao(aplicacao, db, org, regular_user, armazenamento):
    espaco = await _preparar(db, org, regular_user)
    await _post(db, espaco, regular_user.id, "discussion_meu")
    r = await chamar(aplicacao, org, ["posts.meus"], "editar_post", {
        "post": "discussion_meu", "titulo": "Novo", "texto": "Texto novo",
        "imagem_base64": _b64(_png()), "tipo": "png",
    })
    assert not r.is_error, texto(r)
    assert r.structured_content == {
        "post": "discussion_meu", "titulo": "Novo", "edicoes_restantes": 1,
        "url": "https://exemplo.test/community/geral/discussion/meu",
    }
    d = (await db.exec(select(Discussion).where(Discussion.discussion_uuid == "discussion_meu"))).one()
    await db.refresh(d)
    assert d.edit_count == 1 and d.title == "Novo"
    anexo = (await db.exec(select(NoteAttachment))).one()
    assert anexo.scope == "discussion" and anexo.discussion_id == d.id and anexo.mime == "image/png"
    assert "Texto novo" in d.content and anexo.attachment_uuid in d.content
    assert d.content.rfind("image") > d.content.rfind("Texto novo")  # imagem ao fim
    assert len(armazenamento) == 1
    assert await _acoes(db) == ["editar_post", "imagem"]


async def test_editar_post_so_imagem_mantem_o_texto(aplicacao, db, org, regular_user):
    espaco = await _preparar(db, org, regular_user)
    await _post(db, espaco, regular_user.id, "discussion_meu")
    r = await chamar(aplicacao, org, ["posts.meus"], "editar_post",
                     {"post": "discussion_meu", "imagem_base64": _b64(_png()), "tipo": "image/png"})
    assert not r.is_error, texto(r)
    d = (await db.exec(select(Discussion))).one()
    await db.refresh(d)
    assert "texto antigo" in d.content and '"image"' in d.content and d.edit_count == 1


async def test_editar_post_sem_edicoes_restantes(aplicacao, db, org, regular_user, armazenamento):
    espaco = await _preparar(db, org, regular_user)
    await _post(db, espaco, regular_user.id, "discussion_meu", edits=2)
    r = await chamar(aplicacao, org, ["posts.meus"], "editar_post", {"post": "discussion_meu", "titulo": "x"})
    assert r.is_error and texto(r) == "Limite de edições deste post atingido"
    r = await chamar(aplicacao, org, ["posts.meus"], "editar_post",
                     {"post": "discussion_meu", "imagem_base64": _b64(_png()), "tipo": "png"})
    assert r.is_error and texto(r) == "Limite de edições deste post atingido"
    assert armazenamento == {}
    assert (await db.exec(select(NoteAttachment))).all() == []
    assert await _acoes(db) == []


async def test_post_de_outro_autor_nao_encontrado(aplicacao, db, org, regular_user):
    espaco = await _preparar(db, org, regular_user)
    db.add(User(id=50, username="outra", first_name="O", last_name="P", email="outra@exemplo.test",
                password="x", user_uuid="user_outra", creation_date=_agora(), update_date=_agora()))
    await db.commit()
    await _post(db, espaco, 50, "discussion_alheio")
    for post in ("discussion_alheio", "discussion_nenhum"):
        r = await chamar(aplicacao, org, ["posts.meus"], "editar_post", {"post": post, "titulo": "invadido"})
        assert r.is_error and texto(r) == "Post não encontrado"
    d = (await db.exec(select(Discussion))).one()
    await db.refresh(d)
    assert d.title == "Antigo"


async def test_editar_post_privado_e_caderno_nao_encontrado(aplicacao, db, org, regular_user, armazenamento):
    """Post privado é o Caderno (N30): o assistente nunca o edita por ``posts.meus``."""
    espaco = await _preparar(db, org, regular_user)
    privado = await _post(db, espaco, regular_user.id, "discussion_priv")
    privado.visibility = "private"
    db.add(privado)
    await db.commit()
    r = await chamar(aplicacao, org, ["posts.meus"], "editar_post", {
        "post": "discussion_priv", "titulo": "invadido", "texto": "novo", "imagem_base64": _b64(_png()), "tipo": "png"})
    assert r.is_error and texto(r) == "Post não encontrado"
    d = (await db.exec(select(Discussion))).one()
    await db.refresh(d)
    assert d.title == "Antigo" and "texto antigo" in d.content and d.edit_count == 0 and d.visibility == "private"
    assert armazenamento == {}
    assert (await db.exec(select(NoteAttachment))).all() == []
    assert await _acoes(db) == []


# -- avisos --------------------------------------------------------------------


async def test_aviso_so_lider(aplicacao, db, org, regular_user):
    from src.tests.services.mcp_apoio import cliente_mcp, conectar

    await _preparar(db, org, regular_user)
    await _lider(db, org, regular_user)
    token = await conectar(aplicacao, org, ["avisos.publicar"])  # a área só é oferecida a líderes
    args = {"espaco": "community_geral", "titulo": "Aviso", "texto": "Atenção"}
    async with cliente_mcp(aplicacao, token) as sessao:
        vinculo = (await db.exec(select(UserOrganization).where(UserOrganization.user_id == regular_user.id))).one()
        vinculo.role_id = 4  # deixou de ser líder depois de conectar
        db.add(vinculo)
        await db.commit()
        r = await sessao.call_tool("publicar_aviso", args)
        assert r.is_error and texto(r) == "Só líderes deste espaço publicam avisos"
        assert (await db.exec(select(ScheduledPost))).all() == []
        assert await _acoes(db) == []

        vinculo.role_id = 2
        db.add(vinculo)
        await db.commit()
        ok = await sessao.call_tool("publicar_aviso", args)
        assert not ok.is_error, texto(ok)
        assert ok.structured_content["status"] == "publicado"
        d = (await db.exec(select(Discussion))).one()
        assert d.is_pinned is True
        assert await _acoes(db) == ["aviso"]


async def test_aviso_sem_a_area_de_avisos_recusa(aplicacao, db, org, regular_user):
    await _preparar(db, org, regular_user)
    r = await chamar(aplicacao, org, PUBLICAR, "publicar_aviso",
                     {"espaco": "community_geral", "titulo": "Aviso", "texto": "x"})
    assert r.is_error and "Avisos" in texto(r)


def _programado(espaco, autor_id, uuid, *, aviso: bool) -> ScheduledPost:
    return ScheduledPost(
        scheduled_uuid=uuid, org_id=espaco.org_id, author_id=autor_id, community_id=espaco.id,
        publish_at="2099-01-01T13:00:00Z", title="Original", content=_doc("texto original"), label="general",
        status="pendente", is_aviso=aviso, created_at=_agora(), updated_at=_agora(),
    )


async def test_so_publicar_nao_mexe_em_aviso_agendado(aplicacao, db, org, regular_user, armazenamento):
    """Aviso agendado (fixado, notifica) só é gerido com a área Avisos."""
    espaco = await _preparar(db, org, regular_user)
    await _lider(db, org, regular_user)
    db.add(_programado(espaco, regular_user.id, "scheduled_aviso", aviso=True))
    await db.commit()
    from src.tests.services.mcp_apoio import cliente_mcp, conectar

    token = await conectar(aplicacao, org, TRES)  # sem "avisos.publicar"
    async with cliente_mcp(aplicacao, token) as sessao:
        chamadas = [
            ("editar_programado", {"programado": "scheduled_aviso", "titulo": "Trocado", "quando": _quando(3)}),
            ("anexar_imagem", {"programado": "scheduled_aviso", "imagem_base64": _b64(_png()), "tipo": "png"}),
            ("cancelar_programado", {"programado": "scheduled_aviso"}),
        ]
        for ferramenta, args in chamadas:
            r = await sessao.call_tool(ferramenta, args)
            assert r.is_error and texto(r) == "Agendamento não encontrado", (ferramenta, texto(r))
        lista = (await sessao.call_tool("meus_programados", {})).structured_content["result"]
    assert lista == []
    sp = (await db.exec(select(ScheduledPost))).one()
    await db.refresh(sp)
    assert (sp.title, sp.status, sp.publish_at) == ("Original", "pendente", "2099-01-01T13:00:00Z")
    assert armazenamento == {}
    assert (await db.exec(select(ScheduledPostImage))).all() == []
    assert await _acoes(db) == []


async def test_so_avisos_lista_espacos_e_gere_o_proprio_aviso(aplicacao, db, org, regular_user, armazenamento):
    espaco = await _preparar(db, org, regular_user)
    await _lider(db, org, regular_user)
    db.add(_programado(espaco, regular_user.id, "scheduled_aviso", aviso=True))
    db.add(_programado(espaco, regular_user.id, "scheduled_post", aviso=False))
    await db.commit()
    from src.tests.services.mcp_apoio import cliente_mcp, conectar

    token = await conectar(aplicacao, org, ["avisos.publicar"])
    async with cliente_mcp(aplicacao, token) as sessao:
        espacos = await sessao.call_tool("espacos_onde_posso_publicar", {})
        assert not espacos.is_error, texto(espacos)
        assert espacos.structured_content["result"] == [
            {"espaco": "community_geral", "nome": "Geral", "posso_aviso": True}]
        lista = await sessao.call_tool("meus_programados", {})
        assert not lista.is_error, texto(lista)
        assert [p["programado"] for p in lista.structured_content["result"]] == ["scheduled_aviso"]

        editado = await sessao.call_tool("editar_programado", {"programado": "scheduled_aviso", "titulo": "Aviso novo"})
        assert not editado.is_error, texto(editado)
        assert editado.structured_content["titulo"] == "Aviso novo"
        imagem = await sessao.call_tool(
            "anexar_imagem", {"programado": "scheduled_aviso", "imagem_base64": _b64(_png()), "tipo": "png"})
        assert not imagem.is_error, texto(imagem)
        # Post comum agendado precisa da área Publicar: sem ela, é como se não existisse.
        for ferramenta, args in (
            ("editar_programado", {"programado": "scheduled_post", "titulo": "Trocado"}),
            ("anexar_imagem", {"programado": "scheduled_post", "imagem_base64": _b64(_png()), "tipo": "png"}),
            ("cancelar_programado", {"programado": "scheduled_post"}),
        ):
            r = await sessao.call_tool(ferramenta, args)
            assert r.is_error and texto(r) == "Agendamento não encontrado", (ferramenta, texto(r))
        cancelado = await sessao.call_tool("cancelar_programado", {"programado": "scheduled_aviso"})
        assert cancelado.structured_content == {"programado": "scheduled_aviso", "status": "cancelado"}
    comum = (await db.exec(select(ScheduledPost).where(ScheduledPost.scheduled_uuid == "scheduled_post"))).one()
    await db.refresh(comum)
    assert (comum.title, comum.status) == ("Original", "pendente")
    assert await _acoes(db) == ["cancelar_programado", "editar_programado", "imagem"]


async def test_sem_publicar_nem_avisos_recusa_pela_area(aplicacao, db, org, regular_user):
    await _preparar(db, org, regular_user)
    for ferramenta, args in (
        ("espacos_onde_posso_publicar", {}),
        ("editar_programado", {"programado": "scheduled_x", "titulo": "y"}),
        ("cancelar_programado", {"programado": "scheduled_x"}),
    ):
        r = await chamar(aplicacao, org, ["caderno.ler"], ferramenta, args)
        assert r.is_error and "Publicar e agendar" in texto(r), (ferramenta, texto(r))


# -- limites -------------------------------------------------------------------


_sequencia = iter(range(1, 10_000))


def _acao(ctx_conexao, user_id, org_id, nome, quando: datetime) -> McpAction:
    # ``target_uuid`` distinto: linhas idênticas confundem o SQLite na inserção em lote.
    return McpAction(
        connection_id=ctx_conexao, user_id=user_id, org_id=org_id, action=nome, target_uuid=f"alvo_{next(_sequencia)}",
        created_at=quando.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    )


async def _encher(db, conexao_id, user_id, org_id, nomes, alvo, quando):
    """Grava ações de hoje até a contagem do dia chegar a ``alvo`` (conferida pela mesma consulta do limite)."""
    from src.services.mcp.servidor import acoes_no_dia

    hoje = datetime.now(_BRASILIA).date()
    i = 0
    while await acoes_no_dia(db, user_id, nomes, hoje) < alvo:
        db.add(_acao(conexao_id, user_id, org_id, nomes[i % len(nomes)], quando))
        await db.commit()
        i += 1
    assert await acoes_no_dia(db, user_id, nomes, hoje) == alvo


async def test_limite_diario_20_e_imagens_10_por_dia_brasilia(aplicacao, db, org, regular_user):
    await _preparar(db, org, regular_user)
    await _lider(db, org, regular_user)
    await _nota(db, regular_user.id, org.id, "note_a")
    from src.tests.services.mcp_apoio import cliente_mcp, conectar

    token = await conectar(aplicacao, org, TUDO)
    async with cliente_mcp(aplicacao, token) as sessao:
        from src.db.mcp import McpConnection

        conexao = (await db.exec(select(McpConnection))).one()
        inicio_dia = datetime.now(_BRASILIA).replace(hour=0, minute=0, second=0, microsecond=0)
        ontem = inicio_dia - timedelta(minutes=1)
        # 19 de hoje + 30 de antes da meia-noite de Brasília: ainda passa.
        await _encher(db, conexao.id, regular_user.id, org.id, ("publicar", "agendar", "aviso"), 19, inicio_dia)
        for _ in range(30):
            db.add(_acao(conexao.id, regular_user.id, org.id, "publicar", ontem))
        await db.commit()
        ok = await sessao.call_tool("publicar_post", {"espaco": "community_geral", "titulo": "Vigésimo", "texto": "x"})
        assert not ok.is_error, texto(ok)
        # Agora são 20 hoje: a 21ª é recusada, e nada é publicado.
        r = await sessao.call_tool("publicar_post", {"espaco": "community_geral", "titulo": "Vigésimo primeiro", "texto": "x"})
        assert r.is_error and texto(r) == "Limite diário do assistente atingido; tente amanhã ou use o app"
        assert (await db.exec(select(Discussion).where(Discussion.title == "Vigésimo primeiro"))).first() is None
        # O limite vale para as três formas de publicar.
        for ferramenta, args in (
            ("publicar_aviso", {"espaco": "community_geral", "titulo": "a", "texto": "b"}),
            ("publicar_nota_do_caderno", {"nota": "note_a", "espaco": "community_geral"}),
        ):
            recusa = await sessao.call_tool(ferramenta, args)
            assert recusa.is_error and texto(recusa).startswith("Limite diário")

        # Imagens: 9 hoje passam, 10 não; as de ontem não contam.
        programado = (await db.exec(select(ScheduledPost))).first()
        await db.refresh(programado)
        await _encher(db, conexao.id, regular_user.id, org.id, ("imagem",), 9, inicio_dia)
        for _ in range(20):
            db.add(_acao(conexao.id, regular_user.id, org.id, "imagem", ontem))
        await db.commit()
        agendado = await sessao.call_tool("publicar_post", {
            "espaco": "community_geral", "titulo": "x", "texto": "y", "quando": _quando()})
        # (publicar já está no limite: o agendamento só entra se for criado por fora)
        assert agendado.is_error
        from src.db.communities.programados import ScheduledPost as SP
        db.add(SP(scheduled_uuid="scheduled_img", org_id=org.id, author_id=regular_user.id,
                  community_id=1, publish_at="2099-01-01T10:00:00Z", title="t", content="", status="pendente",
                  created_at=_agora(), updated_at=_agora()))
        await db.commit()
        dados = {"programado": "scheduled_img", "imagem_base64": _b64(_png()), "tipo": "png"}
        decima = await sessao.call_tool("anexar_imagem", dados)
        assert not decima.is_error, texto(decima)
        recusada = await sessao.call_tool("anexar_imagem", dados)
        assert recusada.is_error and texto(recusada) == "Limite diário do assistente atingido; tente amanhã ou use o app"


# -- imagens -------------------------------------------------------------------


def test_validar_imagem_aceita_png_jpeg_e_webp():
    from PIL import Image

    for formato, tipo in (("PNG", "png"), ("JPEG", "jpeg"), ("JPEG", "jpg"), ("WEBP", "webp"), ("PNG", "image/png")):
        saida = io.BytesIO()
        Image.new("RGB", (3, 3), (1, 2, 3)).save(saida, format=formato)
        assert imagens.validar_imagem(_b64(saida.getvalue()), tipo) == saida.getvalue()


def test_validar_imagem_recusa_tipo_trocado_grande_e_base64_quebrado():
    png = _png()
    with pytest.raises(ValueError, match="não é do tipo informado"):
        imagens.validar_imagem(_b64(png), "jpeg")
    with pytest.raises(ValueError, match="Tipo de imagem inválido"):
        imagens.validar_imagem(_b64(png), "gif")
    with pytest.raises(ValueError, match="não é base64"):
        imagens.validar_imagem("isto não é base64!!", "png")
    with pytest.raises(ValueError, match="não é base64"):
        imagens.validar_imagem("", "png")
    grande = png + b"\0" * (5 * 1024 * 1024)
    with pytest.raises(ValueError, match="5 MB"):
        imagens.validar_imagem(_b64(grande), "png")
    with pytest.raises(ValueError, match="não é do tipo informado"):
        imagens.validar_imagem(_b64(b"texto qualquer"), "png")


async def test_imagem_invalida_ou_grande(aplicacao, db, org, regular_user, armazenamento):
    espaco = await _preparar(db, org, regular_user)
    await _post(db, espaco, regular_user.id, "discussion_meu")
    criado = await chamar(aplicacao, org, TRES, "publicar_post",
                          {"espaco": "community_geral", "titulo": "A", "texto": "b", "quando": _quando()})
    uuid = criado.structured_content["programado"]
    casos = [
        (_b64(_png()), "jpeg", "A imagem não é do tipo informado."),
        ("%%%", "png", "Imagem inválida: o conteúdo não é base64."),
        (_b64(_png() + b"\0" * (5 * 1024 * 1024)), "png", "Imagem grande demais: o máximo é 5 MB."),
    ]
    for b64, tipo, mensagem in casos:
        r = await chamar(aplicacao, org, TRES, "anexar_imagem", {"programado": uuid, "imagem_base64": b64, "tipo": tipo})
        assert r.is_error and texto(r) == mensagem
        e = await chamar(aplicacao, org, TRES, "editar_post",
                         {"post": "discussion_meu", "imagem_base64": b64, "tipo": tipo})
        assert e.is_error and texto(e) == mensagem
    assert armazenamento == {}
    assert (await db.exec(select(ScheduledPostImage))).all() == []
    assert "imagem" not in await _acoes(db)


async def test_anexar_imagem_so_em_pendente(aplicacao, db, org, regular_user):
    await _preparar(db, org, regular_user)
    publicado = await chamar(aplicacao, org, PUBLICAR, "publicar_post",
                             {"espaco": "community_geral", "titulo": "A", "texto": "b"})
    r = await chamar(aplicacao, org, PUBLICAR, "anexar_imagem", {
        "programado": publicado.structured_content["programado"], "imagem_base64": _b64(_png()), "tipo": "png"})
    assert r.is_error and texto(r) == "Só dá para anexar imagem a um agendamento pendente"


async def test_imagem_de_programado_sai_no_post(aplicacao, db, org, regular_user, armazenamento, fabrica):
    await _preparar(db, org, regular_user)
    criado = await chamar(aplicacao, org, PUBLICAR, "publicar_post",
                          {"espaco": "community_geral", "titulo": "Com foto", "texto": "Legenda", "quando": _quando()})
    uuid = criado.structured_content["programado"]
    r = await chamar(aplicacao, org, PUBLICAR, "anexar_imagem",
                     {"programado": uuid, "imagem_base64": _b64(_png()), "tipo": "png"})
    assert not r.is_error, texto(r)
    assert (await db.exec(select(ScheduledPostImage))).one().mime == "image/png"
    assert len(armazenamento) == 1

    sp = (await db.exec(select(ScheduledPost).where(ScheduledPost.scheduled_uuid == uuid))).one()
    sp.status = "publicando"
    db.add(sp)
    await db.commit()
    feito = await publicador.publicar_programado(db, sp)
    assert feito.status == "publicado"
    d = (await db.exec(select(Discussion).where(Discussion.id == feito.discussion_id))).one()
    anexo = (await db.exec(select(NoteAttachment))).one()
    assert anexo.scope == "discussion" and anexo.discussion_id == d.id and anexo.user_id == regular_user.id
    assert "Legenda" in d.content and anexo.attachment_uuid in d.content
    assert d.content.rfind("image") > d.content.rfind("Legenda")
    # O arquivo do agendamento foi trocado pelo do post.
    assert (await db.exec(select(ScheduledPostImage))).all() == []
    assert list(armazenamento) == [anexo.storage_key]


async def test_cancelar_programado_apaga_as_imagens(aplicacao, db, org, regular_user, armazenamento):
    await _preparar(db, org, regular_user)
    criado = await chamar(aplicacao, org, PUBLICAR, "publicar_post",
                          {"espaco": "community_geral", "titulo": "A", "texto": "b", "quando": _quando()})
    uuid = criado.structured_content["programado"]
    await chamar(aplicacao, org, PUBLICAR, "anexar_imagem",
                 {"programado": uuid, "imagem_base64": _b64(_png()), "tipo": "png"})
    await chamar(aplicacao, org, PUBLICAR, "cancelar_programado", {"programado": uuid})
    assert (await db.exec(select(ScheduledPostImage))).all() == []
    assert armazenamento == {}


# -- registro de ações ---------------------------------------------------------


async def test_cada_escrita_registra_acao(aplicacao, db, org, regular_user):
    espaco = await _preparar(db, org, regular_user)
    await _lider(db, org, regular_user)
    await _post(db, espaco, regular_user.id, "discussion_meu")
    await _nota(db, regular_user.id, org.id, "note_a")

    async def chamada(ferramenta, args):
        r = await chamar(aplicacao, org, TUDO, ferramenta, args)
        assert not r.is_error, texto(r)
        return r.structured_content

    agora = await chamada("publicar_post", {"espaco": "community_geral", "titulo": "A", "texto": "b"})
    futuro = await chamada("publicar_post",
                           {"espaco": "community_geral", "titulo": "B", "texto": "c", "quando": _quando()})
    await chamada("publicar_aviso", {"espaco": "community_geral", "titulo": "Av", "texto": "x"})
    await chamada("publicar_nota_do_caderno", {"nota": "note_a", "espaco": "community_geral"})
    await chamada("editar_programado", {"programado": futuro["programado"], "titulo": "B2"})
    await chamada("anexar_imagem", {"programado": futuro["programado"], "imagem_base64": _b64(_png()), "tipo": "png"})
    await chamada("editar_post", {"post": "discussion_meu", "titulo": "Novo"})
    await chamada("cancelar_programado", {"programado": futuro["programado"]})

    assert await _acoes(db) == sorted([
        "publicar", "agendar", "aviso", "publicar", "editar_programado", "imagem", "editar_post",
        "cancelar_programado",
    ])
    alvos = {a.action: a.target_uuid for a in (await db.exec(select(McpAction))).all()}
    assert alvos["editar_post"] == "discussion_meu" and alvos["agendar"] == futuro["programado"]
    assert agora["status"] == "publicado"


async def test_mcp_write_tools_require_acceptance(aplicacao, db, org, regular_user):
    # N60: every MCP write tool refuses when the person has no current terms
    # acceptance (e.g. a new version not accepted yet), and records nothing.
    from src.db.legal import TermsAcceptance

    espaco = await _preparar(db, org, regular_user)
    await _lider(db, org, regular_user)
    await _post(db, espaco, regular_user.id, "discussion_meu")
    await _nota(db, regular_user.id, org.id, "note_a")
    r = await chamar(aplicacao, org, TUDO, "publicar_post",
                     {"espaco": "community_geral", "titulo": "B", "texto": "c", "quando": _quando()})
    assert not r.is_error, texto(r)
    programado = r.structured_content["programado"]

    for row in (await db.exec(select(TermsAcceptance).where(TermsAcceptance.user_id == regular_user.id))).all():
        await db.delete(row)
    await db.commit()
    antes = await _acoes(db)

    chamadas = [
        ("publicar_post", {"espaco": "community_geral", "titulo": "A", "texto": "b"}),
        ("publicar_aviso", {"espaco": "community_geral", "titulo": "Av", "texto": "x"}),
        ("publicar_nota_do_caderno", {"nota": "note_a", "espaco": "community_geral"}),
        ("editar_programado", {"programado": programado, "titulo": "B2"}),
        ("anexar_imagem", {"programado": programado, "imagem_base64": _b64(_png()), "tipo": "png"}),
        ("editar_post", {"post": "discussion_meu", "titulo": "Novo"}),
        ("cancelar_programado", {"programado": programado}),
        ("despublicar_post", {"post": "discussion_meu"}),
        ("despublicar_post", {"post": "discussion_meu", "confirmar": True, "confirmacao": "x"}),
        ("republicar_post", {"post": "discussion_meu"}),
    ]
    for ferramenta, args in chamadas:
        r = await chamar(aplicacao, org, TUDO, ferramenta, args)
        assert r.is_error, ferramenta
        assert "termos de uso" in texto(r).lower(), (ferramenta, texto(r))
    assert await _acoes(db) == antes
    sp = (await db.exec(select(ScheduledPost).where(ScheduledPost.scheduled_uuid == programado))).one()
    assert sp.title == "B"


# -- revisão: outra org, arquivos órfãos ---------------------------------------


async def _segunda_org(db, user):
    from src.db.organizations import Organization

    outra = Organization(id=2, name="Outra Org", slug="outra-org", email="o@exemplo.test", org_uuid="org_outra",
                         creation_date=_agora(), update_date=_agora())
    db.add(outra)
    await db.commit()
    db.add(UserOrganization(user_id=user.id, org_id=2, role_id=4, creation_date=_agora(), update_date=_agora()))
    await db.commit()
    return await _espaco(db, 2, uuid="community_da_outra", nome="Da outra")


async def test_nao_publica_em_espaco_de_outra_org(aplicacao, db, org, regular_user):
    await _preparar(db, org, regular_user)
    await _lider(db, org, regular_user)
    await _nota(db, regular_user.id, org.id, "note_a")
    await _segunda_org(db, regular_user)
    chamadas = [
        ("publicar_post", {"espaco": "community_da_outra", "titulo": "x", "texto": "y"}),
        ("publicar_post", {"espaco": "community_da_outra", "titulo": "x", "texto": "y", "quando": _quando()}),
        ("publicar_nota_do_caderno", {"nota": "note_a", "espaco": "community_da_outra"}),
        ("publicar_aviso", {"espaco": "community_da_outra", "titulo": "x", "texto": "y"}),
    ]
    for ferramenta, args in chamadas:
        r = await chamar(aplicacao, org, TUDO, ferramenta, args)
        assert r.is_error and texto(r) == "Espaço não encontrado", (ferramenta, texto(r))
    assert (await db.exec(select(ScheduledPost))).all() == []
    assert (await db.exec(select(Discussion))).all() == []
    assert await _acoes(db) == []


async def test_editar_post_recusado_nao_deixa_arquivo(aplicacao, db, org, regular_user, armazenamento):
    espaco = await _preparar(db, org, regular_user)
    espaco.moderation_words = ["proibida"]
    db.add(espaco)
    await db.commit()
    await _post(db, espaco, regular_user.id, "discussion_meu")
    r = await chamar(aplicacao, org, ["posts.meus"], "editar_post", {
        "post": "discussion_meu", "texto": "palavra proibida", "imagem_base64": _b64(_png()), "tipo": "png"})
    assert r.is_error
    assert armazenamento == {}
    assert (await db.exec(select(NoteAttachment))).all() == []
    assert await _acoes(db) == []


async def test_editar_post_falha_depois_de_gravar_mantem_o_arquivo(aplicacao, db, org, regular_user, armazenamento):
    """Se a edição já foi gravada e algo falha depois, o arquivo do anexo gravado não é apagado."""
    from src.services.mcp import ferramentas_escrita

    espaco = await _preparar(db, org, regular_user)
    await _post(db, espaco, regular_user.id, "discussion_meu")
    original = ferramentas_escrita.update_discussion

    async def grava_e_falha(*args, **kwargs):
        await original(*args, **kwargs)
        raise RuntimeError("falha depois do commit")

    with patch.object(ferramentas_escrita, "update_discussion", new=grava_e_falha):
        r = await chamar(aplicacao, org, ["posts.meus"], "editar_post", {
            "post": "discussion_meu", "texto": "Texto novo", "imagem_base64": _b64(_png()), "tipo": "png"})
    assert r.is_error
    anexo = (await db.exec(select(NoteAttachment))).one()
    d = (await db.exec(select(Discussion))).one()
    await db.refresh(d)
    assert anexo.attachment_uuid in d.content
    assert list(armazenamento) == [anexo.storage_key]


# -- relatório do conector (23/12/2026) ---------------------------------------

import json

from src.tests.services.mcp_apoio import cliente_mcp, conectar


def _par(texto, *marcas):
    no = {"type": "text", "text": texto}
    if marcas:
        no["marks"] = list(marcas)
    return {"type": "paragraph", "content": [no]}


_ANEXO = "noteatt_00000000-0000-0000-0000-0000000000aa"
_BLOCOS_COM_VERSICULO = [
    _par("Bom dia"),
    {"type": "blockquote", "content": [_par("— Mateus 5:3 (NVI)")]},
    {"type": "blockquote", "content": [_par("Bem-aventurados os pobres em espírito"), _par("— Mateus 5:3 (BLIVRE)")]},
    {"type": "paragraph", "content": [
        {"type": "text", "text": "graça", "marks": [{"type": "highlight", "attrs": {"cor": "azul"}}]},
    ]},
    {"type": "image", "attrs": {"anexo": _ANEXO, "alt": "Monte"}},
]


async def test_ler_post_e_editar_sem_mudar_nao_perde_versiculo_marca_nem_imagem(aplicacao, db, org, regular_user):
    """Ida e volta ler_post -> editar_post com o mesmo texto: o conteúdo do editor fica igual."""
    espaco = await _preparar(db, org, regular_user)
    d = await _post(db, espaco, regular_user.id, "discussion_meu")
    d.content = json.dumps({"type": "doc", "content": _BLOCOS_COM_VERSICULO}, ensure_ascii=False)
    db.add(d)
    await db.commit()
    token = await conectar(aplicacao, org, ["posts.meus"])
    async with cliente_mcp(aplicacao, token) as sessao:
        lido = await sessao.call_tool("ler_post", {"post": "discussion_meu"})
        assert not lido.is_error, texto(lido)
        r = await sessao.call_tool("editar_post", {"post": "discussion_meu", "texto": lido.structured_content["texto"]})
    assert not r.is_error, texto(r)
    await db.refresh(d)
    assert json.loads(d.content)["content"] == _BLOCOS_COM_VERSICULO
    assert d.edit_count == 1


async def test_publicar_nota_do_caderno_mantem_a_citacao_biblica(aplicacao, db, org, regular_user):
    """A nota sai com o próprio JSON (sem passar por Markdown): a citação fica como estava."""
    await _preparar(db, org, regular_user)
    nota = await _nota(db, regular_user.id, org.id, "note_v")
    nota.content_json = json.dumps({"type": "doc", "content": _BLOCOS_COM_VERSICULO[:3]}, ensure_ascii=False)
    db.add(nota)
    await db.commit()
    r = await chamar(aplicacao, org, PUBLICAR + ["caderno.ler"], "publicar_nota_do_caderno",
                     {"nota": "note_v", "espaco": "community_geral"})
    assert not r.is_error, texto(r)
    assert r.structured_content["url"].startswith("https://exemplo.test/community/geral/discussion/")
    d = (await db.exec(select(Discussion).where(Discussion.discussion_uuid == r.structured_content["post"]))).one()
    assert json.loads(d.content)["content"] == _BLOCOS_COM_VERSICULO[:3]


async def test_descricoes_citam_nomes_reais_e_o_formato(aplicacao, db, org, regular_user):
    await adulto(db, regular_user, org)
    token = await conectar(aplicacao, org, TRES)
    async with cliente_mcp(aplicacao, token) as sessao:
        ferramentas = {f.name: f for f in (await sessao.list_tools()).tools}
    nomes = set(ferramentas)
    for f in ferramentas.values():
        for citado in re.findall(r"\b[a-zà-ú]+(?:_[a-zà-ú]+)+\b", f.description or ""):
            assert citado in nomes or citado in (f.input_schema.get("properties") or {}) or citado in (
                "citacoes_ao_vivo", "sem_titulo",
            ), (f.name, citado)
    assert "espacos_onde_posso_publicar" in ferramentas["publicar_post"].description
    for nome in ("publicar_post", "editar_post", "ler_post", "caderno_ler_nota", "editar_programado"):
        assert '<mark data-cor="' in ferramentas[nome].description, nome


# -- imagem por link (imagem_url) e imagem em publicar_post ---------------------

import httpx

from src.services.mcp import imagem_por_link

_IP_PUBLICO = "93.184.216.34"


@pytest.fixture
def rede_falsa(monkeypatch):
    """DNS e servidor falsos (nada sai para a rede): imagens.exemplo.test é público, interno.exemplo.test não."""
    pedidos = []

    async def resolver(host):
        return {"imagens.exemplo.test": [_IP_PUBLICO], "interno.exemplo.test": ["10.0.0.7"]}[host]

    def tratar(pedido):
        pedidos.append(pedido)
        assert pedido.url.host == _IP_PUBLICO
        return httpx.Response(200, content=_png())

    monkeypatch.setattr(imagem_por_link, "_resolver", resolver)
    monkeypatch.setattr(imagem_por_link, "_transporte", lambda: httpx.MockTransport(tratar))
    return pedidos


async def test_publicar_post_com_imagem_por_link_numa_chamada(aplicacao, db, org, regular_user, armazenamento, rede_falsa):
    await _preparar(db, org, regular_user)
    r = await chamar(aplicacao, org, PUBLICAR, "publicar_post", {
        "espaco": "community_geral", "titulo": "Capa", "texto": "Com capa",
        "imagem_url": "https://imagens.exemplo.test/capa.png", "alt": "Pôr do sol no monte",
    })
    assert not r.is_error, texto(r)
    assert r.structured_content["status"] == "publicado" and r.structured_content["imagem_anexada"] is True
    d = (await db.exec(select(Discussion).where(Discussion.discussion_uuid == r.structured_content["post"]))).one()
    anexo = (await db.exec(select(NoteAttachment))).one()
    assert anexo.discussion_id == d.id and anexo.mime == "image/png"
    blocos = json.loads(d.content)["content"]
    assert blocos[-1] == {"type": "image", "attrs": {"anexo": anexo.attachment_uuid, "alt": "Pôr do sol no monte"}}
    assert d.edit_count == 0
    assert list(armazenamento) == [anexo.storage_key] and len(rede_falsa) == 1
    assert await _acoes(db) == ["imagem", "publicar"]


async def test_publicar_post_com_link_interno_e_recusado_e_nada_sai(aplicacao, db, org, regular_user, armazenamento, rede_falsa):
    await _preparar(db, org, regular_user)
    for url in ("https://interno.exemplo.test/x.png", "https://169.254.169.254/latest/meta-data", "http://imagens.exemplo.test/a.png"):
        r = await chamar(aplicacao, org, PUBLICAR, "publicar_post",
                         {"espaco": "community_geral", "titulo": "X", "texto": "y", "imagem_url": url})
        assert r.is_error, url
    assert texto(r) == imagem_por_link.MSG_LINK
    assert (await db.exec(select(Discussion))).all() == [] and (await db.exec(select(ScheduledPost))).all() == []
    assert rede_falsa == [] and armazenamento == {} and await _acoes(db) == []


async def test_publicar_post_agendado_com_imagem_em_base64(aplicacao, db, org, regular_user, armazenamento):
    await _preparar(db, org, regular_user)
    r = await chamar(aplicacao, org, PUBLICAR, "publicar_post", {
        "espaco": "community_geral", "titulo": "Depois", "texto": "x", "quando": _quando(),
        "imagem_base64": _b64(_png()), "tipo": "png",
    })
    assert not r.is_error, texto(r)
    assert r.structured_content["status"] == "pendente" and r.structured_content["imagem_anexada"] is True
    assert (await db.exec(select(ScheduledPostImage))).one().mime == "image/png"
    assert sorted(await _acoes(db)) == ["agendar", "imagem"]


async def test_imagem_em_base64_e_link_juntos_recusa(aplicacao, db, org, regular_user):
    await _preparar(db, org, regular_user)
    r = await chamar(aplicacao, org, PUBLICAR, "publicar_post", {
        "espaco": "community_geral", "titulo": "X", "texto": "y",
        "imagem_base64": _b64(_png()), "tipo": "png", "imagem_url": "https://imagens.exemplo.test/a.png",
    })
    assert r.is_error and texto(r) == "Envie a imagem em imagem_base64 ou em imagem_url, não nos dois."
    assert (await db.exec(select(Discussion))).all() == []


async def test_anexar_imagem_e_editar_post_por_link(aplicacao, db, org, regular_user, armazenamento, rede_falsa):
    espaco = await _preparar(db, org, regular_user)
    await _post(db, espaco, regular_user.id, "discussion_meu")
    criado = await chamar(aplicacao, org, PUBLICAR, "publicar_post",
                          {"espaco": "community_geral", "titulo": "A", "texto": "b", "quando": _quando()})
    r = await chamar(aplicacao, org, PUBLICAR, "anexar_imagem", {
        "programado": criado.structured_content["programado"], "imagem_url": "https://imagens.exemplo.test/a.png"})
    assert not r.is_error, texto(r)
    assert (await db.exec(select(ScheduledPostImage))).one().mime == "image/png"
    interno = await chamar(aplicacao, org, PUBLICAR, "anexar_imagem", {
        "programado": criado.structured_content["programado"], "imagem_url": "https://interno.exemplo.test/a.png"})
    assert interno.is_error and texto(interno) == imagem_por_link.MSG_LINK_INTERNO

    e = await chamar(aplicacao, org, ["posts.meus"], "editar_post", {
        "post": "discussion_meu", "imagem_url": "https://imagens.exemplo.test/a.png", "alt": "Foto"})
    assert not e.is_error, texto(e)
    d = (await db.exec(select(Discussion).where(Discussion.discussion_uuid == "discussion_meu"))).one()
    await db.refresh(d)
    assert json.loads(d.content)["content"][-1]["attrs"]["alt"] == "Foto" and d.edit_count == 1
    assert len(rede_falsa) == 2


# -- despublicar e republicar (item 5, aprovado em 23/12/2026) -------------------

from src.db.communities.discussion_comments import DiscussionComment
from src.db.communities.discussion_reactions import DiscussionReaction
from src.db.communities.social import CommunityNotification
from src.services.mcp import ferramentas_escrita

MEUS = ["posts.meus"]


async def _com_conversa(db, d, autor_id):
    for i in range(2):
        db.add(DiscussionComment(discussion_id=d.id, author_id=autor_id, content=f"c{i}", comment_uuid=f"comment_{i}"))
    db.add(DiscussionReaction(discussion_id=d.id, user_id=autor_id, emoji="🙏", reaction_uuid="reaction_1"))
    await db.commit()


async def _sessao(aplicacao, org, escopos=MEUS):
    return cliente_mcp(aplicacao, await conectar(aplicacao, org, escopos))


async def test_despublicar_sem_confirmar_so_mostra_o_resumo(aplicacao, db, org, regular_user):
    espaco = await _preparar(db, org, regular_user)
    d = await _post(db, espaco, regular_user.id, "discussion_meu")
    await _com_conversa(db, d, regular_user.id)
    async with await _sessao(aplicacao, org) as sessao:
        r = await sessao.call_tool("despublicar_post", {"post": "discussion_meu"})
        falso = await sessao.call_tool("despublicar_post", {"post": "discussion_meu", "confirmar": False})
    assert not r.is_error, texto(r)
    resumo = r.structured_content
    assert resumo["confirmado"] is False
    assert (resumo["post"], resumo["titulo"], resumo["espaco"]) == ("discussion_meu", "Antigo", "Geral")
    assert resumo["criado_em"] == "2026-12-20T06:00:00-03:00"
    assert (resumo["comentarios"], resumo["reacoes"]) == (2, 1)
    assert "republicar_post" in resumo["como_desfazer"] and resumo["o_que_acontece"]
    assert resumo["confirmacao"] and resumo["expira_em"]
    assert not falso.is_error and falso.structured_content["confirmado"] is False
    await db.refresh(d)
    assert d.visibility == "public"
    assert await _acoes(db) == []


async def test_despublicar_confirmado_tira_do_ar_e_republicar_desfaz(aplicacao, db, org, regular_user):
    espaco = await _preparar(db, org, regular_user)
    d = await _post(db, espaco, regular_user.id, "discussion_meu", edits=1)
    d.is_pinned = True
    db.add(d)
    await db.commit()
    await _com_conversa(db, d, regular_user.id)
    notificacoes_antes = len((await db.exec(select(CommunityNotification))).all())
    async with await _sessao(aplicacao, org) as sessao:
        resumo = (await sessao.call_tool("despublicar_post", {"post": "discussion_meu"})).structured_content
        feito = await sessao.call_tool("despublicar_post", {
            "post": "discussion_meu", "confirmar": True, "confirmacao": resumo["confirmacao"]})
        de_novo = await sessao.call_tool("despublicar_post", {
            "post": "discussion_meu", "confirmar": True, "confirmacao": resumo["confirmacao"]})
        lido = await sessao.call_tool("ler_post", {"post": "discussion_meu"})
        lista = _lista_de(await sessao.call_tool("meus_posts", {}))
        # O limite diário de publicações esgotado não impede o republicar.
        for _ in range(20):
            db.add(McpAction(connection_id=1, user_id=regular_user.id, org_id=org.id, action="publicar",
                             target_uuid="x", created_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")))
        await db.commit()
        volta = await sessao.call_tool("republicar_post", {"post": "discussion_meu"})
        outra_volta = await sessao.call_tool("republicar_post", {"post": "discussion_meu"})
    assert not feito.is_error, texto(feito)
    assert feito.structured_content["confirmado"] is True and feito.structured_content["status"] == "despublicado"
    assert de_novo.is_error  # confirmação vale uma vez só
    assert lido.is_error and texto(lido) == "Post não encontrado" and lista == []
    assert not volta.is_error, texto(volta)
    assert volta.structured_content["status"] == "publicado"
    assert volta.structured_content["url"] == "https://exemplo.test/community/geral/discussion/meu"
    assert outra_volta.is_error and texto(outra_volta) == "Post não encontrado"
    await db.refresh(d)
    # Volta como era: mesma data (não sobe no feed), fixado, mesmas edições, conversa preservada.
    assert d.visibility == "public" and d.is_pinned is True
    assert d.creation_date == "2026-12-20 09:00:00" and d.edit_count == 1
    assert len((await db.exec(select(DiscussionComment))).all()) == 2
    assert len((await db.exec(select(DiscussionReaction))).all()) == 1
    assert len((await db.exec(select(CommunityNotification))).all()) == notificacoes_antes
    acoes = [a for a in await _acoes(db) if a != "publicar"]
    assert acoes == ["despublicar_post_fixado", "republicar_post"]


def _lista_de(resultado):
    assert not resultado.is_error, texto(resultado)
    return resultado.structured_content["result"]


async def test_confirmacao_presa_ao_post_a_pessoa_e_ao_tempo(aplicacao, db, org, regular_user, monkeypatch):
    espaco = await _preparar(db, org, regular_user)
    a = await _post(db, espaco, regular_user.id, "discussion_a")
    b = await _post(db, espaco, regular_user.id, "discussion_b")
    async with await _sessao(aplicacao, org) as sessao:
        sem = await sessao.call_tool("despublicar_post", {"post": "discussion_a", "confirmar": True})
        inventada = await sessao.call_tool("despublicar_post", {"post": "discussion_a", "confirmar": True, "confirmacao": "abc"})
        do_a = (await sessao.call_tool("despublicar_post", {"post": "discussion_a"})).structured_content["confirmacao"]
        no_b = await sessao.call_tool("despublicar_post", {"post": "discussion_b", "confirmar": True, "confirmacao": do_a})
        # Vencida (10 minutos): o relógio anda 11 minutos.
        real = ferramentas_escrita._agora_monotonico
        monkeypatch.setattr(ferramentas_escrita, "_agora_monotonico", lambda: real() + 11 * 60)
        vencida = await sessao.call_tool("despublicar_post", {"post": "discussion_a", "confirmar": True, "confirmacao": do_a})
    # Outra conexão (outro assistente) não usa a confirmação desta.
    monkeypatch.setattr(ferramentas_escrita, "_agora_monotonico", real)
    async with await _sessao(aplicacao, org) as outra:
        do_a2 = (await outra.call_tool("despublicar_post", {"post": "discussion_a"})).structured_content["confirmacao"]
    async with await _sessao(aplicacao, org) as terceira:
        alheia = await terceira.call_tool("despublicar_post", {"post": "discussion_a", "confirmar": True, "confirmacao": do_a2})
    for r in (sem, inventada, no_b, vencida, alheia):
        assert r.is_error and texto(r) == ferramentas_escrita.MSG_CONFIRMACAO
    for d in (a, b):
        await db.refresh(d)
        assert d.visibility == "public"
    assert await _acoes(db) == []


async def test_despublicar_ou_republicar_post_de_outra_pessoa_recusa(aplicacao, db, org, regular_user):
    espaco = await _preparar(db, org, regular_user)
    db.add(User(id=50, username="outra", first_name="O", last_name="P", email="outra@exemplo.test",
                password="x", user_uuid="user_outra", creation_date=_agora(), update_date=_agora()))
    await db.commit()
    alheio = await _post(db, espaco, 50, "discussion_alheio")
    aviso = await _post(db, espaco, 50, "discussion_aviso_alheio")
    aviso.is_pinned = True
    privado = await _post(db, espaco, 50, "discussion_privado_alheio")
    privado.visibility = "private"
    db.add_all([aviso, privado])
    await db.commit()
    async with await _sessao(aplicacao, org) as sessao:
        respostas = [await sessao.call_tool("despublicar_post", {"post": u})
                     for u in ("discussion_alheio", "discussion_aviso_alheio", "discussion_nenhum")]
        respostas.append(await sessao.call_tool("republicar_post", {"post": "discussion_privado_alheio"}))
    for r in respostas:
        assert r.is_error and texto(r) == "Post não encontrado"
        assert "confirmacao" not in texto(r)
    for d, vis in ((alheio, "public"), (aviso, "public"), (privado, "private")):
        await db.refresh(d)
        assert d.visibility == vis
    assert await _acoes(db) == []


async def test_republicar_so_desfaz_o_que_o_assistente_despublicou(aplicacao, db, org, regular_user):
    """Post privado que nunca foi despublicado pelo assistente é do Caderno (N30): fica onde está."""
    espaco = await _preparar(db, org, regular_user)
    nota = await _post(db, espaco, regular_user.id, "discussion_caderno")
    nota.visibility = "private"
    db.add(nota)
    await db.commit()
    r = await chamar(aplicacao, org, MEUS, "republicar_post", {"post": "discussion_caderno"})
    assert r.is_error and texto(r) == "Post não encontrado"
    await db.refresh(nota)
    assert nota.visibility == "private"
