"""N59: leitura completa opcional do post compartilhado.

O autor adulto pode liberar a leitura inteira do post no link público
(``/compartilhado/{uuid}``, a página ``/p/``) para quem não tem conta. Tudo é
conferido de novo a cada leitura: a opção ligada, o post ainda compartilhável
e o autor ainda adulto (mês de nascimento desconhecido = menor). Se alguma
condição cai, o link volta à prévia de sempre (ou a 404, quando o post deixa
de ser compartilhável).

As imagens publicadas pelo Caderno (``/notes/discussion-attachments``) seguem
a mesma regra para o visitante: abrem só quando a leitura completa vale.

Nada de RBAC é mockado: as regras reais rodam contra o SQLite.
"""

from datetime import datetime

import pytest
from fastapi import HTTPException
from sqlmodel import select
from starlette.requests import Request

from src.db.communities.communities import Community
from src.db.communities.discussions import Discussion
from src.db.notes import NoteAttachment
from src.db.user_organizations import UserOrganization
from src.db.usergroup_resources import UserGroupResource
from src.db.usergroups import UserGroup
from src.db.users import AnonymousUser, PublicUser, User
from src.routers.communities.membros import router as membros_router
from src.services.communities import membros, social
from src.services.notes import attachments as att_svc


AREA_A = "community_area_a"
AREA_B = "community_area_b"
ADULTO = "1990-01"
TEXTO = "palavra " * 100
CONTEUDO = (
    '{"type":"doc","content":[{"type":"paragraph","content":'
    '[{"type":"text","text":"' + TEXTO.strip() + '"}]}]}'
)
ANEXO = "noteatt_11111111-1111-1111-1111-111111111111"


def _now() -> str:
    return str(datetime.now())


def _req() -> Request:
    return Request({"type": "http", "method": "GET", "path": "/", "headers": [], "query_string": b"",
                    "client": ("127.0.0.1", 1)})


async def _user(db, org, *, id, username, role_id, birth_month=None):
    u = User(
        id=id, username=username, first_name=username.title(), last_name="Teste",
        email=f"{username}@test.com", password="hashed_password",
        user_uuid=f"user_{username}", birth_month=birth_month,
        creation_date=_now(), update_date=_now(),
    )
    db.add(u)
    await db.commit()
    db.add(UserOrganization(user_id=u.id, org_id=org.id, role_id=role_id,
                            creation_date=_now(), update_date=_now()))
    await db.commit()
    return PublicUser(id=u.id, username=u.username, first_name=u.first_name,
                      last_name=u.last_name, email=u.email, user_uuid=u.user_uuid)


async def _community(db, org, *, id, uuid, name, public=True, settings=None):
    c = Community(
        id=id, org_id=org.id, name=name, description=name, public=public,
        thumbnail_image="", community_uuid=uuid, moderation_words=[], moderation_settings=settings,
        creation_date="2026-11-01", update_date="2026-11-01",
    )
    db.add(c)
    await db.commit()
    await db.refresh(c)
    return c


async def _discussion(db, community, author_id, *, uuid, label="general", content=CONTEUDO):
    d = Discussion(
        title=f"Post {uuid}", content=content, label=label,
        community_id=community.id, org_id=community.org_id, author_id=author_id,
        discussion_uuid=uuid, upvote_count=0, edit_count=0, is_pinned=False,
        is_locked=False, visibility="public",
        creation_date="2026-11-10T00:00:00+00:00", update_date="2026-11-10T00:00:00+00:00",
    )
    db.add(d)
    await db.commit()
    await db.refresh(d)
    return d


async def _recarregar(db, model, **where):
    col, valor = next(iter(where.items()))
    return (await db.execute(select(model).where(getattr(model, col) == valor))).scalars().first()


@pytest.fixture
async def mundo(db, org, regular_user, user_role):
    """``Área A`` é pública e aberta; ``Área B`` é pública, mas ligada a um
    grupo de usuários (área restrita). ``autora`` é adulta; ``jovem`` não
    informou o mês de nascimento."""
    autora = await _user(db, org, id=5, username="autora", role_id=user_role.id, birth_month=ADULTO)
    jovem = await _user(db, org, id=6, username="jovem", role_id=user_role.id)
    area_a = await _community(db, org, id=10, uuid=AREA_A, name="Área A")
    area_b = await _community(db, org, id=11, uuid=AREA_B, name="Área B")
    g = UserGroup(id=1, org_id=org.id, name="Grupo", description="", usergroup_uuid="usergroup_g",
                  creation_date=_now(), update_date=_now())
    db.add(g)
    await db.commit()
    db.add(UserGroupResource(usergroup_id=g.id, resource_uuid=AREA_B, org_id=org.id,
                             creation_date=_now(), update_date=_now()))
    await db.commit()
    return dict(org=org, autora=autora, jovem=jovem, membro=regular_user, anon=AnonymousUser(),
                area_a=area_a, area_b=area_b)


# ---------------------------------------------------------------------------
# Ligar e desligar
# ---------------------------------------------------------------------------


async def test_autor_adulto_liga_e_link_mostra_tudo(db, mundo):
    m = mundo
    await _discussion(db, m["area_a"], m["autora"].id, uuid="discussion_pub")
    r = await membros.set_leitura_completa(db, m["autora"], "discussion_pub", True)
    assert r == {"enabled": True}
    p = await membros.get_shared_post(db, m["org"].id, "discussion_pub")
    assert p.leitura_completa is True
    assert p.content == CONTEUDO
    # Sem comentários, reações ou nomes de quem comentou.
    dump = p.model_dump()
    assert not any(k in dump for k in ("comments", "reactions", "comment_count"))
    assert "autora@test.com" not in str(dump)

    # Desligar sempre funciona e o link volta à prévia.
    assert await membros.set_leitura_completa(db, m["autora"], "discussion_pub", False) == {"enabled": False}
    p = await membros.get_shared_post(db, m["org"].id, "discussion_pub")
    assert p.leitura_completa is False and p.content is None


async def test_nao_autor_recebe_403(db, mundo):
    m = mundo
    await _discussion(db, m["area_a"], m["autora"].id, uuid="discussion_pub")
    for quem, enabled in ((m["membro"], True), (m["membro"], False)):
        with pytest.raises(HTTPException) as exc:
            await membros.set_leitura_completa(db, quem, "discussion_pub", enabled)
        assert exc.value.status_code == 403
    with pytest.raises(HTTPException) as exc:
        await membros.set_leitura_completa(db, m["anon"], "discussion_pub", True)
    assert exc.value.status_code == 401
    d = await _recarregar(db, Discussion, discussion_uuid="discussion_pub")
    assert d.leitura_completa_publica is False


async def test_autor_sem_mes_de_nascimento_nao_liga(db, mundo):
    m = mundo
    await _discussion(db, m["area_a"], m["jovem"].id, uuid="discussion_jovem")
    with pytest.raises(HTTPException) as exc:
        await membros.set_leitura_completa(db, m["jovem"], "discussion_jovem", True)
    assert exc.value.status_code == 400
    assert exc.value.detail == "AUTOR_NAO_ADULTO"
    d = await _recarregar(db, Discussion, discussion_uuid="discussion_jovem")
    assert d.leitura_completa_publica is False
    # Desligar sempre funciona.
    assert await membros.set_leitura_completa(db, m["jovem"], "discussion_jovem", False) == {"enabled": False}


async def test_post_nao_compartilhavel_nao_liga(db, mundo):
    m = mundo
    casos = [
        await _discussion(db, m["area_b"], m["autora"].id, uuid="discussion_grupo"),
        await _discussion(db, m["area_a"], m["autora"].id, uuid="discussion_oracao", label="oracao"),
    ]
    off = await _discussion(db, m["area_a"], m["autora"].id, uuid="discussion_off")
    off.share_disabled = True
    db.add(off)
    await db.commit()
    casos.append(off)
    for d in casos:
        with pytest.raises(HTTPException) as exc:
            await membros.set_leitura_completa(db, m["autora"], d.discussion_uuid, True)
        assert exc.value.status_code == 400, d.discussion_uuid
        assert exc.value.detail == "POST_NAO_COMPARTILHAVEL"
        salvo = await _recarregar(db, Discussion, discussion_uuid=d.discussion_uuid)
        assert salvo.leitura_completa_publica is False


async def test_ligado_mas_perdeu_condicao_volta_a_previa(db, mundo):
    m, org = mundo, mundo["org"]

    # 1) O autor desliga o compartilhamento: 404.
    await _discussion(db, m["area_a"], m["autora"].id, uuid="discussion_um")
    await membros.set_leitura_completa(db, m["autora"], "discussion_um", True)
    d = await _recarregar(db, Discussion, discussion_uuid="discussion_um")
    d.share_disabled = True
    db.add(d)
    await db.commit()
    with pytest.raises(HTTPException) as exc:
        await membros.get_shared_post(db, org.id, "discussion_um")
    assert exc.value.status_code == 404

    # 2) O autor passa a não ter mês de nascimento: prévia, sem conteúdo.
    await _discussion(db, m["area_a"], m["autora"].id, uuid="discussion_dois")
    await membros.set_leitura_completa(db, m["autora"], "discussion_dois", True)
    assert (await membros.get_shared_post(db, org.id, "discussion_dois")).content == CONTEUDO
    autora = await _recarregar(db, User, id=m["autora"].id)
    autora.birth_month = None
    db.add(autora)
    await db.commit()
    p = await membros.get_shared_post(db, org.id, "discussion_dois")
    assert p.content is None
    assert p.leitura_completa is False
    assert p.truncated is True and len(p.excerpt) <= 281

    # 3) O post vira privado: 404.
    autora.birth_month = ADULTO
    db.add(autora)
    await db.commit()
    await _discussion(db, m["area_a"], m["autora"].id, uuid="discussion_tres")
    await membros.set_leitura_completa(db, m["autora"], "discussion_tres", True)
    d = await _recarregar(db, Discussion, discussion_uuid="discussion_tres")
    d.visibility = "private"
    db.add(d)
    await db.commit()
    with pytest.raises(HTTPException) as exc:
        await membros.get_shared_post(db, org.id, "discussion_tres")
    assert exc.value.status_code == 404


async def test_previa_continua_igual_sem_a_opcao(db, mundo):
    m = mundo
    await _discussion(db, m["area_a"], m["autora"].id, uuid="discussion_pub")
    p = await membros.get_shared_post(db, m["org"].id, "discussion_pub")
    assert p.leitura_completa is False
    assert p.content is None
    assert p.title == "Post discussion_pub"
    assert p.author_name == "Autora Teste"
    assert p.truncated is True and len(p.excerpt) <= 281
    assert TEXTO.strip() not in p.excerpt


async def test_autor_ve_o_estado_da_opcao_e_os_outros_nao(db, mundo):
    m = mundo
    await _discussion(db, m["area_a"], m["autora"].id, uuid="discussion_pub")

    async def estado(quem):
        return (await social.get_faith_reactions(_req(), db, quem, "discussion_pub")).share.leitura_completa

    assert await estado(m["autora"]) is False
    await membros.set_leitura_completa(db, m["autora"], "discussion_pub", True)
    assert await estado(m["autora"]) is True
    # Outro membro logado nunca recebe o valor real.
    assert await estado(m["membro"]) is False
    await membros.set_leitura_completa(db, m["autora"], "discussion_pub", False)
    assert await estado(m["autora"]) is False


def test_rota_put_leitura_completa_existe():
    rotas = {(r.path, tuple(sorted(r.methods))) for r in membros_router.routes}
    assert ("/discussions/{discussion_uuid}/leitura-completa", ("PUT",)) in rotas


# ---------------------------------------------------------------------------
# Imagens do post publicado pelo Caderno
# ---------------------------------------------------------------------------


async def _anexo(db, d):
    db.add(NoteAttachment(attachment_uuid=ANEXO, user_id=d.author_id, org_id=d.org_id, scope="discussion",
                          discussion_id=d.id, storage_key="1/2/" + "a" * 32 + ".png", mime="image/png",
                          size=10, created_at="2026-01-01"))
    await db.commit()


async def _post_com_anexo(db, m, *, ligar=True):
    d = await _discussion(db, m["area_a"], m["autora"].id, uuid="discussion_img")
    await _anexo(db, d)
    if ligar:
        await membros.set_leitura_completa(db, m["autora"], "discussion_img", True)
    return d


async def test_visitante_abre_imagem_com_leitura_completa_valendo(db, mundo):
    m = mundo
    await _post_com_anexo(db, m)
    att = await att_svc.discussion_attachment(_req(), db, m["anon"], ANEXO)
    assert att.attachment_uuid == ANEXO


async def test_visitante_recusado_com_a_opcao_desligada(db, mundo):
    m = mundo
    await _post_com_anexo(db, m, ligar=False)
    with pytest.raises(HTTPException) as exc:
        await att_svc.discussion_attachment(_req(), db, m["anon"], ANEXO)
    assert exc.value.status_code == 403


async def test_visitante_recusado_quando_autor_sem_mes_de_nascimento(db, mundo):
    m = mundo
    await _post_com_anexo(db, m)
    autora = await _recarregar(db, User, id=m["autora"].id)
    autora.birth_month = None
    db.add(autora)
    await db.commit()
    with pytest.raises(HTTPException) as exc:
        await att_svc.discussion_attachment(_req(), db, m["anon"], ANEXO)
    assert exc.value.status_code == 403


async def test_visitante_recusado_quando_post_deixa_de_ser_compartilhavel(db, mundo):
    m = mundo
    d = await _post_com_anexo(db, m)
    d = await _recarregar(db, Discussion, id=d.id)
    d.share_disabled = True
    db.add(d)
    await db.commit()
    with pytest.raises(HTTPException) as exc:
        await att_svc.discussion_attachment(_req(), db, m["anon"], ANEXO)
    assert exc.value.status_code == 403


async def test_logado_continua_igual_nas_imagens(db, mundo):
    m = mundo
    await _post_com_anexo(db, m, ligar=False)
    att = await att_svc.discussion_attachment(_req(), db, m["membro"], ANEXO)
    assert att.attachment_uuid == ANEXO


# ---------------------------------------------------------------------------
# Limite por IP do visitante (o /p/ e o /api/og chamam a API pelo servidor
# Next, que repassa o IP do visitante; a API lê com get_client_ip)
# ---------------------------------------------------------------------------


@pytest.fixture
async def cliente_api(db):
    from fastapi import FastAPI
    from httpx import ASGITransport, AsyncClient

    from src.core.events.database import get_db_session

    app = FastAPI()
    app.include_router(membros_router, prefix="/api/v1/social")
    app.dependency_overrides[get_db_session] = lambda: db
    # Conexão direta de um endereço local (o servidor Next / o proxy).
    transporte = ASGITransport(app=app, client=("127.0.0.1", 1))
    async with AsyncClient(transport=transporte, base_url="http://test") as c:
        yield c


async def test_compartilhado_limite_separado_por_ip_do_visitante(db, mundo, cliente_api):
    from unittest.mock import patch

    m = mundo
    await _discussion(db, m["area_a"], m["autora"].id, uuid="discussion_pub")
    chaves: list[str] = []
    contagem: dict[str, int] = {}

    def limitador(key, max_attempts, window):
        chaves.append(key)
        contagem[key] = contagem.get(key, 0) + 1
        return contagem[key] <= max_attempts, contagem[key], 0

    url = f"/api/v1/social/compartilhado/discussion_pub?org_id={m['org'].id}"
    visitante_a = {"X-Forwarded-For": "192.0.2.10"}
    visitante_b = {"X-Forwarded-For": "192.0.2.20"}
    with patch("src.services.security.rate_limiting.check_rate_limit", side_effect=limitador):
        for _ in range(120):
            assert (await cliente_api.get(url, headers=visitante_a)).status_code == 200
        assert (await cliente_api.get(url, headers=visitante_a)).status_code == 429
        # Outro visitante, mesmo servidor Next: balde próprio.
        assert (await cliente_api.get(url, headers=visitante_b)).status_code == 200
        # Sem cabeçalho repassado: cai no IP da conexão.
        assert (await cliente_api.get(url)).status_code == 200

    assert set(chaves) == {"shared_post:192.0.2.10", "shared_post:192.0.2.20", "shared_post:127.0.0.1"}


# ---------------------------------------------------------------------------
# Motivo do bloqueio (só para o autor, §10.5) e autor menor com mês informado
# ---------------------------------------------------------------------------


def _mes_de_quem_tem_17_anos() -> str:
    from datetime import date

    hoje = date.today()
    return f"{hoje.year - 17:04d}-{hoje.month:02d}"


async def test_bloqueio_da_leitura_completa_so_para_o_autor(db, mundo, user_role):
    m = mundo
    menor = await _user(db, m["org"], id=7, username="menor", role_id=user_role.id,
                        birth_month=_mes_de_quem_tem_17_anos())
    await _discussion(db, m["area_a"], m["autora"].id, uuid="discussion_adulta")
    await _discussion(db, m["area_a"], m["jovem"].id, uuid="discussion_sem_mes")
    await _discussion(db, m["area_a"], menor.id, uuid="discussion_menor")

    async def bloqueio(quem, uuid):
        return (await social.get_faith_reactions(_req(), db, quem, uuid)).share.leitura_completa_bloqueio

    assert await bloqueio(m["autora"], "discussion_adulta") is None
    assert await bloqueio(m["jovem"], "discussion_sem_mes") == "AUTOR_NAO_ADULTO"
    assert await bloqueio(menor, "discussion_menor") == "AUTOR_NAO_ADULTO"
    # Quem não é o autor nunca recebe o motivo (não revela a idade de ninguém).
    for quem in (m["membro"], m["autora"]):
        assert await bloqueio(quem, "discussion_menor") is None
    assert await bloqueio(m["membro"], "discussion_sem_mes") is None


async def test_autor_menor_com_mes_informado_nao_liga(db, mundo, user_role):
    m = mundo
    menor = await _user(db, m["org"], id=7, username="menor", role_id=user_role.id,
                        birth_month=_mes_de_quem_tem_17_anos())
    await _discussion(db, m["area_a"], menor.id, uuid="discussion_menor")
    with pytest.raises(HTTPException) as exc:
        await membros.set_leitura_completa(db, menor, "discussion_menor", True)
    assert exc.value.status_code == 400
    assert exc.value.detail == "AUTOR_NAO_ADULTO"
    d = await _recarregar(db, Discussion, discussion_uuid="discussion_menor")
    assert d.leitura_completa_publica is False


async def test_area_vira_restrita_com_leitura_ligada_link_e_imagem_fecham(db, mundo):
    """Leitura completa ligada e a área passa a ser de um grupo: o post deixa
    de ser compartilhável, então o link dá 404 e a imagem é negada."""
    m = mundo
    await _post_com_anexo(db, m)
    assert (await membros.get_shared_post(db, m["org"].id, "discussion_img")).content == CONTEUDO

    db.add(UserGroupResource(usergroup_id=1, resource_uuid=AREA_A, org_id=m["org"].id,
                             creation_date=_now(), update_date=_now()))
    await db.commit()

    with pytest.raises(HTTPException) as exc:
        await membros.get_shared_post(db, m["org"].id, "discussion_img")
    assert exc.value.status_code == 404
    with pytest.raises(HTTPException) as exc:
        await att_svc.discussion_attachment(_req(), db, m["anon"], ANEXO)
    assert exc.value.status_code == 403
