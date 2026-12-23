"""Descoberta em "Pessoas visíveis" (N55, etapa 2): busca, sugestões etc.

Os helpers de montagem do mundo ficam no nível do módulo para as próximas
tarefas da etapa 2 estenderem este arquivo sem importar fixtures de outro módulo.
"""

from datetime import date, datetime, timedelta

import pytest
from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient
from sqlmodel import select
from starlette.requests import Request

from src.core.events.database import get_db_session

from src.db.communities.communities import Community
from src.db.communities.discussion_comments import DiscussionComment
from src.db.communities.discussions import Discussion
from src.db.communities.social import CommunityProfile, CommunityProfileConsent, ConsentAccept, UserFollow
from src.db.user_organizations import UserOrganization
from src.db.usergroup_resources import UserGroupResource
from src.db.usergroup_user import UserGroupUser
from src.db.usergroups import UserGroup
from src.db.users import PublicUser, User
from src.routers.communities.social import router as social_router
from src.security.auth import get_current_user
from src.services.communities import bloqueios, consentimento, descoberta, social
from src.services.communities.social import _filtro_busca


def _now() -> str:
    return str(datetime.now())


def _months_ago(years: int) -> str:
    t = date.today()
    idx = t.year * 12 + (t.month - 1) - years * 12
    return f"{idx // 12:04d}-{idx % 12 + 1:02d}"


ADULTO = _months_ago(30)
MENOR = _months_ago(10)


# ---------------------------------------------------------------------------
# Montagem do mundo (reutilizável)
# ---------------------------------------------------------------------------


async def criar_usuario(db, org, role_id, *, id, username, first_name, last_name):
    """Cria um membro da org e devolve o PublicUser."""
    u = User(
        id=id, username=username, first_name=first_name, last_name=last_name,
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


async def aceitar(db, org, user, birth_month=ADULTO):
    """Aceite de visibilidade (adulto por padrão)."""
    return await consentimento.accept_consent(db, user, org.id, ConsentAccept(birth_month=birth_month, birth_day=15))


async def criar_adulto_visivel(db, org, role_id, *, id, username, first_name, last_name):
    user = await criar_usuario(db, org, role_id, id=id, username=username,
                               first_name=first_name, last_name=last_name)
    await aceitar(db, org, user)
    return user


async def criar_menor(db, org, role_id, *, id, username, first_name, last_name):
    """Menor de idade que tentou aceitar: fica 'underage', sem consentimento."""
    user = await criar_usuario(db, org, role_id, id=id, username=username,
                               first_name=first_name, last_name=last_name)
    await aceitar(db, org, user, MENOR)
    return user


async def criar_sem_aceite(db, org, role_id, *, id, username, first_name, last_name):
    return await criar_usuario(db, org, role_id, id=id, username=username,
                               first_name=first_name, last_name=last_name)


async def criar_revogado(db, org, role_id, *, id, username, first_name, last_name):
    user = await criar_adulto_visivel(db, org, role_id, id=id, username=username,
                                      first_name=first_name, last_name=last_name)
    await consentimento.revoke_consent(db, user, org.id)
    return user


async def bloquear(db, org, quem, alvo):
    await bloqueios.block_person(db, quem, org.id, alvo.user_uuid)


async def seguir(db, org, quem, alvo):
    await social.follow_person(db, quem, org.id, alvo.user_uuid)


def uuids(pessoas):
    return sorted(p.user_uuid for p in pessoas)


@pytest.fixture
async def mundo_busca(db, org, regular_user, user_role):
    """``regular_user`` é quem busca. Pessoas visíveis e invisíveis misturadas."""
    r = user_role.id
    await aceitar(db, org, regular_user)
    return dict(
        org=org,
        viewer=regular_user,
        maria_silva=await criar_adulto_visivel(db, org, r, id=20, username="msilva", first_name="Maria", last_name="Silva"),
        maria_souza=await criar_adulto_visivel(db, org, r, id=21, username="msouza", first_name="Maria", last_name="Souza"),
        joao=await criar_adulto_visivel(db, org, r, id=22, username="joaop", first_name="João", last_name="Pereira"),
        menor=await criar_menor(db, org, r, id=23, username="mariinha", first_name="Maria", last_name="Silva"),
        sem_aceite=await criar_sem_aceite(db, org, r, id=24, username="mariasa", first_name="Maria", last_name="Silva"),
        revogado=await criar_revogado(db, org, r, id=25, username="mariarev", first_name="Maria", last_name="Silva"),
        bloqueado=await criar_adulto_visivel(db, org, r, id=26, username="mariablq", first_name="Maria", last_name="Silva"),
    )


# ---------------------------------------------------------------------------
# Busca
# ---------------------------------------------------------------------------


async def test_busca_por_nome_composto_exige_todos_os_termos(db, mundo_busca):
    m = mundo_busca
    res = await social.list_people(db, m["viewer"], m["org"].id, q="maria silva")
    assert "user_msilva" in uuids(res)
    assert "user_msouza" not in uuids(res)
    assert "user_joaop" not in uuids(res)


@pytest.mark.parametrize("q", ["%", "_", "\\", "100%"])
async def test_busca_com_porcentagem_e_underscore_nao_vira_curinga(db, mundo_busca, q):
    m = mundo_busca
    assert await social.list_people(db, m["viewer"], m["org"].id, q=q) == []


async def test_busca_ignora_maiusculas_e_espacos_extras(db, mundo_busca):
    m = mundo_busca
    a = await social.list_people(db, m["viewer"], m["org"].id, q="maria silva")
    b = await social.list_people(db, m["viewer"], m["org"].id, q="   MARIA    SiLvA  ")
    assert uuids(a) == uuids(b) and "user_msilva" in uuids(b)


async def test_busca_nao_acha_menor_sem_aceite_nem_bloqueado(db, mundo_busca):
    m = mundo_busca
    await bloquear(db, m["org"], m["viewer"], m["bloqueado"])
    res = uuids(await social.list_people(db, m["viewer"], m["org"].id, q="maria silva"))
    assert res == ["user_msilva"]


def test_filtro_busca_limita_termos():
    assert _filtro_busca("  MARIA   Silva ") == ["maria", "silva"]
    assert _filtro_busca("") == [] and _filtro_busca("   ") == []
    assert len(_filtro_busca("a b c d e f")) == 4
    assert _filtro_busca("x" * 100) == ["x" * 60]
    assert _filtro_busca("50%_\\") == ["50\\%\\_\\\\"]


# ---------------------------------------------------------------------------
# Fontes de sugestão (Task 3)
# ---------------------------------------------------------------------------

HOJE = date(2026, 12, 14)


def _req() -> Request:
    return Request({"type": "http", "method": "GET", "path": "/", "headers": [], "query_string": b""})


def _dia(dias_atras: int) -> str:
    """ISO como as datas das discussões/comentários, relativo a HOJE."""
    return f"{(HOJE - timedelta(days=dias_atras)).isoformat()}T12:00:00+00:00"


async def criar_comunidade(db, org, *, id, uuid):
    c = Community(
        id=id, org_id=org.id, name=f"Espaco {uuid}", description="", public=True,
        thumbnail_image="", community_uuid=uuid, course_id=None,
        moderation_words=[], creation_date="2026-11-01", update_date="2026-11-01",
    )
    db.add(c)
    await db.commit()
    await db.refresh(c)
    return c


async def fechar_comunidade(db, org, comunidade, membros, *, id):
    """Grupo que fecha a comunidade (UserGroupResource) com ``membros``."""
    g = UserGroup(id=id, org_id=org.id, name=f"grupo{id}", description="",
                  usergroup_uuid=f"usergroup_{id}", creation_date=_now(), update_date=_now())
    db.add(g)
    await db.commit()
    db.add(UserGroupResource(usergroup_id=g.id, resource_uuid=comunidade.community_uuid,
                             org_id=org.id, creation_date=_now(), update_date=_now()))
    for u in membros:
        db.add(UserGroupUser(usergroup_id=g.id, user_id=u.id, org_id=org.id,
                             creation_date=_now(), update_date=_now()))
    await db.commit()


async def postar(db, comunidade, autor, *, uuid, dias_atras=1, visibility="public", moderation_state=None):
    d = Discussion(
        title=f"Post {uuid}", content="Corpo", label="general",
        community_id=comunidade.id, org_id=comunidade.org_id, author_id=autor.id,
        discussion_uuid=uuid, upvote_count=0, edit_count=0, is_pinned=False,
        is_locked=False, visibility=visibility, moderation_state=moderation_state,
        creation_date=_dia(dias_atras), update_date=_dia(dias_atras),
    )
    db.add(d)
    await db.commit()
    await db.refresh(d)
    return d


async def comentar(db, discussao, autor, *, uuid, dias_atras=1, moderation_state=None):
    c = DiscussionComment(
        content="Comentario", discussion_id=discussao.id, author_id=autor.id,
        comment_uuid=uuid, upvote_count=0, moderation_state=moderation_state,
        creation_date=_dia(dias_atras), update_date=_dia(dias_atras),
    )
    db.add(c)
    await db.commit()
    return c


async def definir_datas_aceite(db, user, org, *, primeiro, ultimo):
    """Fixa first_accepted_at / accepted_at (strings, formato de social._now)."""
    row = (await db.execute(select(CommunityProfileConsent).where(
        CommunityProfileConsent.user_id == user.id, CommunityProfileConsent.org_id == org.id,
    ))).scalars().one()
    row.first_accepted_at = f"{primeiro.isoformat()} 10:00:00.000000"
    row.accepted_at = f"{ultimo.isoformat()} 10:00:00.000000"
    db.add(row)
    await db.commit()


async def _espacos(db, m):
    return await descoberta.candidatos_mesmos_espacos(
        _req(), db, m["viewer"], m["org"], m["viewer"].id, hoje=HOJE)


@pytest.fixture
async def mundo_sugestoes(db, org, user_role, mundo_busca):
    """Leitor + msilva/msouza/joao; espaços A, B (abertos) e R (restrito, todos dentro)."""
    m = dict(mundo_busca)
    m["role_id"] = user_role.id
    m["a"] = await criar_comunidade(db, org, id=1, uuid="community_a")
    m["b"] = await criar_comunidade(db, org, id=2, uuid="community_b")
    m["r"] = await criar_comunidade(db, org, id=3, uuid="community_r")
    await fechar_comunidade(db, org, m["r"], [m["viewer"], m["maria_silva"], m["joao"]], id=1)
    return m


async def test_seguidos_por_quem_sigo_traz_so_quem_meus_seguidos_seguem(db, mundo_sugestoes):
    m = mundo_sugestoes
    org, viewer = m["org"], m["viewer"]
    await seguir(db, org, viewer, m["maria_silva"])        # eu sigo msilva
    await seguir(db, org, m["maria_silva"], m["joao"])     # msilva segue joao
    # Seguir direto na tabela: a fonte é crua (os filtros comuns vêm depois).
    db.add(UserFollow(follower_id=m["maria_souza"].id, followed_id=m["menor"].id, org_id=org.id,
                      creation_date=_now()))
    await db.commit()
    res = await descoberta.candidatos_seguidos_por_quem_sigo(db, org.id, viewer.id)
    assert res == {m["joao"].id}
    assert await descoberta._seguidos_de(db, org.id, set()) == set()
    assert await descoberta._seguidos_de(db, org.id, {m["maria_souza"].id}) == {m["menor"].id}


async def test_novos_membros_so_dentro_de_30_dias_e_reaceite_nao_renova(db, mundo_sugestoes):
    m = mundo_sugestoes
    org = m["org"]
    # 40 dias atrás, com re-aceite ontem: não é novo.
    await definir_datas_aceite(db, m["maria_silva"], org,
                               primeiro=HOJE - timedelta(days=40), ultimo=HOJE - timedelta(days=1))
    # 10 dias atrás: novo.
    await definir_datas_aceite(db, m["joao"], org,
                               primeiro=HOJE - timedelta(days=10), ultimo=HOJE - timedelta(days=10))
    res = await descoberta.candidatos_novos_membros(db, org.id, hoje=HOJE)
    assert m["joao"].id in res
    assert m["maria_silva"].id not in res


async def test_mesmos_espacos_exige_participacao_do_leitor_e_do_candidato_em_espaco_aberto_legivel(db, mundo_sugestoes):
    m = mundo_sugestoes
    v = m["viewer"]
    pa = await postar(db, m["a"], v, uuid="d_a_viewer")
    await postar(db, m["a"], m["maria_silva"], uuid="d_a_msilva")           # candidato por post
    await comentar(db, pa, m["maria_souza"], uuid="c_a_msouza")             # candidato por comentário
    await postar(db, m["b"], m["joao"], uuid="d_b_joao")                    # leitor não participou em B
    res = await _espacos(db, m)
    assert {m["maria_silva"].id, m["maria_souza"].id} <= res
    assert m["joao"].id not in res
    # leitor participando só por comentário também vale
    pb = await postar(db, m["b"], m["joao"], uuid="d_b_joao2")
    await comentar(db, pb, v, uuid="c_b_viewer")
    assert m["joao"].id in await _espacos(db, m)


async def test_mesmos_espacos_ignora_espaco_restrito_mesmo_com_os_dois_participando(db, mundo_sugestoes):
    m = mundo_sugestoes
    await postar(db, m["r"], m["viewer"], uuid="d_r_viewer")
    await postar(db, m["r"], m["maria_silva"], uuid="d_r_msilva")
    await postar(db, m["r"], m["joao"], uuid="d_r_joao")
    res = await _espacos(db, m)
    assert res - {m["viewer"].id} == set()


async def test_mesmos_espacos_ignora_post_oculto_pela_moderacao_e_fora_da_janela_de_90_dias(db, mundo_sugestoes):
    m = mundo_sugestoes
    v = m["viewer"]
    pa = await postar(db, m["a"], v, uuid="d_a_viewer")
    await postar(db, m["a"], m["maria_silva"], uuid="d_oculto", moderation_state="hidden")
    await postar(db, m["a"], m["joao"], uuid="d_antigo", dias_atras=120)
    await postar(db, m["a"], m["maria_souza"], uuid="d_privado", visibility="private")
    await comentar(db, pa, m["menor"], uuid="c_oculto", moderation_state="hidden")
    res = await _espacos(db, m)
    assert res - {v.id} == set()
    # participação antiga do leitor não conta como participação na janela
    await postar(db, m["b"], m["maria_silva"], uuid="d_b_msilva")
    await postar(db, m["b"], v, uuid="d_b_viewer_antigo", dias_atras=100)
    assert m["maria_silva"].id not in await _espacos(db, m)


async def test_novos_membros_limite_de_30_dias_e_data_nula(db, mundo_sugestoes):
    m = mundo_sugestoes
    org = m["org"]
    await definir_datas_aceite(db, m["maria_silva"], org,
                               primeiro=HOJE - timedelta(days=30), ultimo=HOJE - timedelta(days=30))
    await definir_datas_aceite(db, m["maria_souza"], org,
                               primeiro=HOJE - timedelta(days=31), ultimo=HOJE - timedelta(days=31))
    row = (await db.execute(select(CommunityProfileConsent).where(
        CommunityProfileConsent.user_id == m["joao"].id,
        CommunityProfileConsent.org_id == org.id))).scalars().one()
    row.first_accepted_at = None
    db.add(row)
    await db.commit()
    res = await descoberta.candidatos_novos_membros(db, org.id, hoje=HOJE)
    assert m["maria_silva"].id in res
    assert m["maria_souza"].id not in res
    assert m["joao"].id not in res


# ---------------------------------------------------------------------------
# Sugestões combinadas (Task 4)
# ---------------------------------------------------------------------------


async def _fixar_aceites(db, org, pessoas, dias):
    for p in pessoas:
        await definir_datas_aceite(db, p, org, primeiro=HOJE - timedelta(days=dias),
                                   ultimo=HOJE - timedelta(days=dias))


async def _novos_so(db, m, novos, extras=()):
    """Só ``novos`` ficam dentro da janela de 30 dias; os demais adultos aceitos, fora dela."""
    todos = [m[k] for k in ("maria_silva", "maria_souza", "joao", "bloqueado")] + list(extras)
    await _fixar_aceites(db, m["org"], [p for p in todos if p not in novos], 100)
    await _fixar_aceites(db, m["org"], list(novos), 5)


async def _sugerir(db, m, limit=None):
    kw = {} if limit is None else {"limit": limit}
    return await descoberta.suggest_people(_req(), db, m["viewer"], m["org"].id, hoje=HOJE, **kw)


async def _todos_novos(db, m):
    """Todos os adultos aceitos da mundo_busca viram 'novos' (5 dias)."""
    await _fixar_aceites(db, m["org"], [m[k] for k in ("maria_silva", "maria_souza", "joao", "bloqueado", "revogado")], 5)


async def test_sugestoes_excluem_self_seguidos_bloqueados_nos_dois_sentidos(db, mundo_sugestoes):
    m = mundo_sugestoes
    org, viewer = m["org"], m["viewer"]
    await _fixar_aceites(db, org, [viewer, m["maria_silva"], m["maria_souza"], m["joao"], m["bloqueado"]], 5)
    await seguir(db, org, viewer, m["maria_silva"])
    await bloquear(db, org, viewer, m["bloqueado"])
    await bloquear(db, org, m["joao"], viewer)
    res = await _sugerir(db, m)
    assert uuids(res) == ["user_msouza"]


async def test_sugestoes_excluem_menor_sem_idade_sem_aceite_revogado_e_moderado(db, mundo_sugestoes):
    m = mundo_sugestoes
    org, viewer = m["org"], m["viewer"]
    await _fixar_aceites(db, org, [m["maria_silva"], m["maria_souza"], m["joao"], m["bloqueado"], m["revogado"]], 5)
    # Moderado: perfil fora do ar.
    perfil = (await db.execute(select(CommunityProfile).where(
        CommunityProfile.user_id == m["bloqueado"].id, CommunityProfile.org_id == org.id))).scalars().one()
    perfil.moderation_state = "hidden"
    db.add(perfil)
    # Quem eu sigo (msilva) segue todos os invisíveis: nenhum pode vir por essa fonte.
    await seguir(db, org, viewer, m["maria_silva"])
    for k in ("menor", "sem_aceite", "revogado", "bloqueado"):
        db.add(UserFollow(follower_id=m["maria_silva"].id, followed_id=m[k].id, org_id=org.id, creation_date=_now()))
    await db.commit()
    res = await _sugerir(db, m)
    assert uuids(res) == ["user_joaop", "user_msouza"]


async def test_sugestoes_respeitam_grupo_restrito_do_leitor(db, mundo_sugestoes):
    m = mundo_sugestoes
    org = m["org"]
    await _todos_novos(db, m)
    outra = await criar_comunidade(db, org, id=4, uuid="community_x")
    await fechar_comunidade(db, org, outra, [m["maria_souza"]], id=2)   # o leitor não é deste grupo
    res = uuids(await _sugerir(db, m))
    assert "user_msouza" not in res
    assert {"user_msilva", "user_joaop"} <= set(res)


async def test_sugestoes_um_motivo_por_pessoa_na_prioridade_fixa(db, mundo_sugestoes):
    m = mundo_sugestoes
    org, viewer = m["org"], m["viewer"]
    ana = await criar_adulto_visivel(db, org, m["role_id"], id=30, username="ana", first_name="Ana", last_name="Lima")
    await _novos_so(db, m, [m["maria_silva"], m["maria_souza"], m["joao"], ana], extras=[ana])
    await seguir(db, org, viewer, m["maria_silva"])
    await seguir(db, org, m["maria_silva"], m["joao"])          # joao: seguido por quem sigo (+ novo + espaço)
    pa = await postar(db, m["a"], viewer, uuid="d_a_viewer")
    await postar(db, m["a"], m["joao"], uuid="d_a_joao")
    await comentar(db, pa, m["maria_souza"], uuid="c_a_msouza")  # msouza: espaço (+ novo)
    res = await _sugerir(db, m)
    assert [(p.user_uuid, p.reason) for p in res] == [
        ("user_joaop", "followed_by_following"),
        ("user_msouza", "shared_space"),
        ("user_ana", "new_member"),
    ]


async def test_sugestoes_nao_ordenam_por_seguidores(db, mundo_sugestoes):
    m = mundo_sugestoes
    org = m["org"]
    await _novos_so(db, m, [m["maria_silva"], m["maria_souza"], m["joao"]])
    await seguir(db, org, m["joao"], m["maria_souza"])
    await seguir(db, org, m["maria_silva"], m["maria_souza"])
    res = await _sugerir(db, m)
    assert [p.user_uuid for p in res] == ["user_joaop", "user_msilva", "user_msouza"]
    assert {p.user_uuid: p.follower_count for p in res}["user_msouza"] == 2


async def test_sugestoes_limit_e_vazio_sem_candidatos(db, org, regular_user):
    await aceitar(db, org, regular_user)
    vazio = dict(org=org, viewer=regular_user)
    assert await _sugerir(db, vazio) == []
    assert await _sugerir(db, vazio, limit=5) == []


async def test_sugestoes_cortam_no_limit(db, mundo_sugestoes):
    m = mundo_sugestoes
    await _novos_so(db, m, [m["maria_silva"], m["maria_souza"], m["joao"]])
    res = await _sugerir(db, m, limit=2)
    assert [p.user_uuid for p in res] == ["user_joaop", "user_msilva"]


async def test_sugestoes_exigem_membro(db, org, mundo_sugestoes):
    fora = User(id=90, username="fora", first_name="Fora", last_name="Org", email="fora@test.com",
                password="x", user_uuid="user_fora", creation_date=_now(), update_date=_now())
    db.add(fora)
    await db.commit()
    pub = PublicUser(id=90, username="fora", first_name="Fora", last_name="Org",
                     email="fora@test.com", user_uuid="user_fora")
    with pytest.raises(HTTPException) as exc:
        await descoberta.suggest_people(_req(), db, pub, org.id)
    assert exc.value.status_code == 403


async def test_sugestoes_nao_usam_intermediario_revogado_bloqueado_ou_moderado(db, mundo_sugestoes):
    m = mundo_sugestoes
    org, viewer = m["org"], m["viewer"]
    r = m["role_id"]
    ana = await criar_adulto_visivel(db, org, r, id=30, username="ana", first_name="Ana", last_name="Lima")
    carol = await criar_adulto_visivel(db, org, r, id=31, username="carol", first_name="Carol", last_name="Dias")
    eve = await criar_adulto_visivel(db, org, r, id=32, username="eve", first_name="Eve", last_name="Nunes")
    ok = await criar_adulto_visivel(db, org, r, id=33, username="okk", first_name="Ok", last_name="Meio")
    # Ninguém é "novo": só a fonte "seguidos por quem sigo" poderia trazê-los.
    todos = [m["maria_silva"], m["maria_souza"], m["joao"], m["bloqueado"], ana, carol, eve, ok]
    await _fixar_aceites(db, org, todos, 100)
    # Meios: msilva (revoga depois), msouza (moderado), bloqueado (bloqueio), ok (controle válido).
    for meio in (m["maria_silva"], m["maria_souza"], m["bloqueado"], ok):
        await seguir(db, org, viewer, meio)
    await consentimento.revoke_consent(db, m["maria_silva"], org.id)
    perfil = (await db.execute(select(CommunityProfile).where(
        CommunityProfile.user_id == m["maria_souza"].id, CommunityProfile.org_id == org.id))).scalars().one()
    perfil.moderation_state = "hidden"
    db.add(perfil)
    await db.commit()
    await bloquear(db, org, viewer, m["bloqueado"])   # desfaz o seguir; refaz direto na tabela
    db.add(UserFollow(follower_id=viewer.id, followed_id=m["bloqueado"].id, org_id=org.id, creation_date=_now()))
    await db.commit()
    for meio, alvo in ((m["maria_silva"], m["joao"]), (m["maria_souza"], ana), (m["bloqueado"], carol), (ok, eve)):
        db.add(UserFollow(follower_id=meio.id, followed_id=alvo.id, org_id=org.id, creation_date=_now()))
    await db.commit()
    res = await _sugerir(db, m)
    assert [(p.user_uuid, p.reason) for p in res] == [("user_eve", "followed_by_following")]


async def test_rota_sugestoes_nao_colide_com_people_uuid(db, org, mundo_sugestoes):
    m = mundo_sugestoes
    await _fixar_aceites(db, org, [m["maria_silva"]], 0)
    app = FastAPI()
    app.include_router(social_router, prefix="/api/v1/social")
    app.dependency_overrides[get_db_session] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: m["viewer"]
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        r = await c.get("/api/v1/social/people/suggestions", params={"org_id": org.id})
        assert r.status_code == 200
        corpo = r.json()
        assert isinstance(corpo, list)
        assert all(set(p) >= {"user_uuid", "reason"} and "email" not in p for p in corpo)
        assert (await c.get("/api/v1/social/people/suggestions", params={"org_id": org.id, "limit": 31})).status_code == 422
        assert (await c.get("/api/v1/social/people/suggestions", params={"org_id": org.id, "limit": 0})).status_code == 422
    app.dependency_overrides.clear()


async def test_sugestoes_nao_usam_ponte_em_grupo_restrito_que_o_leitor_nao_ve(db, mundo_sugestoes):
    m = mundo_sugestoes
    org, viewer = m["org"], m["viewer"]
    carol = await criar_adulto_visivel(db, org, m["role_id"], id=31, username="carol", first_name="Carol", last_name="Dias")
    todos = [m[k] for k in ("maria_silva", "maria_souza", "joao", "bloqueado")] + [carol]
    await _fixar_aceites(db, org, todos, 100)     # ninguém é "novo": só a ponte poderia trazer carol
    ponte = m["maria_souza"]
    await seguir(db, org, viewer, ponte)
    await seguir(db, org, ponte, carol)
    outra = await criar_comunidade(db, org, id=4, uuid="community_x")
    await fechar_comunidade(db, org, outra, [ponte], id=2)   # o leitor não é deste grupo
    res = await _sugerir(db, m)
    assert "user_carol" not in [p.user_uuid for p in res]
    # Controle: com o leitor no mesmo grupo, a ponte volta a valer.
    db.add(UserGroupUser(usergroup_id=2, user_id=viewer.id, org_id=org.id,
                         creation_date=_now(), update_date=_now()))
    await db.commit()
    res = await _sugerir(db, m)
    assert [(p.user_uuid, p.reason) for p in res if p.user_uuid == "user_carol"] == [("user_carol", "followed_by_following")]


async def _leitor_sem_aceite_vigente(db, org, role_id, caso):
    if caso == "menor":
        return await criar_menor(db, org, role_id, id=40, username="leitor", first_name="Leitor", last_name="X")
    if caso == "sem_aceite":
        return await criar_sem_aceite(db, org, role_id, id=40, username="leitor", first_name="Leitor", last_name="X")
    if caso == "revogado":
        return await criar_revogado(db, org, role_id, id=40, username="leitor", first_name="Leitor", last_name="X")
    user = await criar_adulto_visivel(db, org, role_id, id=40, username="leitor", first_name="Leitor", last_name="X")
    row = (await db.execute(select(User).where(User.id == user.id))).scalars().one()
    row.birth_month = None                      # sem idade informada
    db.add(row)
    await db.commit()
    return user


@pytest.mark.parametrize("caso", ["menor", "sem_idade", "sem_aceite", "revogado"])
async def test_sugestoes_vazias_para_leitor_sem_aceite_vigente(db, mundo_sugestoes, caso):
    m = dict(mundo_sugestoes)
    await _todos_novos(db, m)
    m["viewer"] = await _leitor_sem_aceite_vigente(db, m["org"], m["role_id"], caso)
    assert await _sugerir(db, m) == []


async def test_sugestoes_leitor_adulto_com_aceite_ainda_recebe(db, mundo_sugestoes):
    m = mundo_sugestoes
    await _todos_novos(db, m)
    assert uuids(await _sugerir(db, m)) != []
