"""Descoberta em "Pessoas visíveis" (N55, etapa 2): busca, sugestões etc.

Os helpers de montagem do mundo ficam no nível do módulo para as próximas
tarefas da etapa 2 estenderem este arquivo sem importar fixtures de outro módulo.
"""

from datetime import date, datetime

import pytest

from src.db.communities.social import ConsentAccept
from src.db.user_organizations import UserOrganization
from src.db.users import PublicUser, User
from src.services.communities import bloqueios, consentimento, social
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
    return await consentimento.accept_consent(db, user, org.id, ConsentAccept(birth_month=birth_month))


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
