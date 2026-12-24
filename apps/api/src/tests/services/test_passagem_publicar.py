"""Passagem do dia: o post diário às 00:01 de Brasília e o agendador."""

import asyncio
import importlib.util
import json
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import JSON
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool
from sqlmodel import SQLModel, select

from src.db.communities.discussions import Discussion
from src.db.communities.membros import CommunityOrgSettings
from src.db.passagem import STATUS_FALHOU, STATUS_PUBLICADO, DailyPassagePost
from src.db.roles import Role
from src.services.communities.publicador import FALHA_SEM_PERMISSAO, FALHA_TERMOS
from src.services.passagem import agendador, publicar
from src.services.passagem.lista import ItemPassagem, ListaInvalida, ListaPassagem
from src.tests.services.legal_apoio import aceitar
from src.tests.services.test_posts_programados import (  # noqa: F401 (fixtures)
    _espaco,
    _pessoa,
    fabrica,
    sem_efeitos_externos,
)

LISTA = ListaPassagem(
    versao=1,
    inicio=date(2027, 3, 10),
    itens=(ItemPassagem("MRK.1.1-8", "P1"), ItemPassagem("MRK.1.9-13", "P2")),
)
AS_0001 = datetime(2027, 3, 10, 3, 1, tzinfo=timezone.utc)  # 00:01 em Brasília
ANTES = datetime(2027, 3, 10, 2, 59, tzinfo=timezone.utc)  # 23:59 do dia 9


@pytest.fixture
async def engine(tmp_path):
    """Arquivo com uma conexão por sessão: a corrida usa conexões de verdade."""
    for table in SQLModel.metadata.tables.values():
        for col in table.columns:
            if isinstance(col.type, JSONB):
                col.type = JSON()
    eng = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'p.db'}", poolclass=NullPool)
    async with eng.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)
    yield eng
    await eng.dispose()


async def _configurar(db, org_id, community_id, author_id):
    db.add(CommunityOrgSettings(
        org_id=org_id, passagem_community_id=community_id, passagem_author_id=author_id,
    ))
    await db.commit()


@pytest.fixture
async def mundo(db, org, user_role):
    autor = await _pessoa(db, org, id=20, username="igreja", role_id=user_role.id)
    espaco = await _espaco(db, org, id=30, uuid="community_passagem")
    await aceitar(db, autor.id)
    return dict(org=org, autor=autor, espaco=espaco)


@pytest.fixture
async def configurado(db, mundo):
    await _configurar(db, mundo["org"].id, mundo["espaco"].id, mundo["autor"].id)
    return mundo


async def _posts(db):
    return (await db.execute(select(Discussion).order_by(Discussion.id))).scalars().all()


async def _linhas(db):
    return (await db.execute(
        select(DailyPassagePost).order_by(DailyPassagePost.org_id).execution_options(populate_existing=True)
    )).scalars().all()


def test_dia_e_hora_de_brasilia():
    assert publicar.dia_brasilia_de(ANTES) == date(2027, 3, 9)
    assert publicar.dia_brasilia_de(AS_0001) == date(2027, 3, 10)
    assert publicar.ja_e_hora(datetime(2027, 3, 10, 3, 0, 59, tzinfo=timezone.utc)) is False
    assert publicar.ja_e_hora(AS_0001) is True
    assert publicar.ja_e_hora(ANTES) is True  # 23:59 ainda vale para o dia 9


async def test_publica_as_0001_de_brasilia(db, configurado, sem_efeitos_externos):
    m = configurado
    linha = await publicar.publicar_passagem_do_dia(db, m["org"].id, AS_0001, lista=LISTA)
    assert linha.status == STATUS_PUBLICADO and linha.motivo is None
    assert linha.dia == date(2027, 3, 10) and linha.ref == "MRK.1.1-8"

    [post] = await _posts(db)
    assert linha.discussion_id == post.id
    assert post.title == "Marcos 1:1-8"
    assert post.author_id == m["autor"].id and post.community_id == m["espaco"].id
    assert post.label == "general"
    pergunta, link = json.loads(post.content)["content"]
    assert pergunta["content"] == [{"type": "text", "text": "P1"}]
    assert link["content"] == [{
        "type": "text", "text": "Ler a passagem",
        "marks": [{"type": "link", "attrs": {"href": "/biblia?ref=MRK.1.1-8"}}],
    }]


async def test_antes_da_meia_noite_de_brasilia_nao_publica(db, configurado, fabrica, sem_efeitos_externos):
    assert await agendador.run_tick(ANTES, session_factory=fabrica, lista=LISTA) == 0
    # 00:00 em ponto: ainda não.
    meia_noite = datetime(2027, 3, 10, 3, 0, tzinfo=timezone.utc)
    assert await agendador.run_tick(meia_noite, session_factory=fabrica, lista=LISTA) == 0
    assert await _posts(db) == [] and await _linhas(db) == []


async def test_idempotente_e_corrida(db, configurado, fabrica, sem_efeitos_externos):
    org_id = configurado["org"].id

    async def uma():
        async with fabrica() as s:
            return await publicar.publicar_passagem_do_dia(s, org_id, AS_0001, lista=LISTA)

    resultados = await asyncio.gather(uma(), uma())
    assert len([r for r in resultados if r is not None]) == 1
    assert await agendador.run_tick(AS_0001, session_factory=fabrica, lista=LISTA) == 0
    assert len(await _posts(db)) == 1 and len(await _linhas(db)) == 1


async def test_replica_que_perde_o_insert_devolve_none(db, configurado, fabrica, sem_efeitos_externos):
    """A outra réplica não viu a linha ainda: quem decide é a unicidade."""
    org_id = configurado["org"].id
    async with fabrica() as s:
        assert await publicar.publicar_passagem_do_dia(s, org_id, AS_0001, lista=LISTA)
    with patch.object(publicar, "_ja_tem_linha", new=AsyncMock(return_value=False)):
        async with fabrica() as s:
            assert await publicar.publicar_passagem_do_dia(s, org_id, AS_0001, lista=LISTA) is None
    assert len(await _posts(db)) == 1


async def test_dia_seguinte_publica_o_proximo_item(db, configurado, fabrica, sem_efeitos_externos):
    assert await agendador.run_tick(AS_0001, session_factory=fabrica, lista=LISTA) == 1
    amanha = datetime(2027, 3, 11, 3, 1, tzinfo=timezone.utc)
    assert await agendador.run_tick(amanha, session_factory=fabrica, lista=LISTA) == 1
    assert [p.title for p in await _posts(db)] == ["Marcos 1:1-8", "Marcos 1:9-13"]


async def test_autor_sem_aceite_fica_falhou(db, org, user_role, fabrica, sem_efeitos_externos):
    autor = await _pessoa(db, org, id=21, username="semaceite", role_id=user_role.id)
    espaco = await _espaco(db, org, id=31, uuid="community_p2")
    await _configurar(db, org.id, espaco.id, autor.id)

    assert await agendador.run_tick(AS_0001, session_factory=fabrica, lista=LISTA) == 0
    [linha] = await _linhas(db)
    assert linha.status == STATUS_FALHOU and linha.motivo == FALHA_TERMOS
    assert linha.discussion_id is None

    # Mesmo que aceite depois, o dia já foi registrado: não tenta de novo.
    await aceitar(db, autor.id)
    assert await agendador.run_tick(AS_0001, session_factory=fabrica, lista=LISTA) == 0
    assert await _posts(db) == []


async def test_autor_fora_da_org_fica_falhou(db, mundo, other_org, fabrica, sem_efeitos_externos):
    db.add(Role(id=9, name="User2", org_id=other_org.id, role_uuid="role_u2", rights={},
                creation_date="", update_date=""))
    await db.commit()
    fora = await _pessoa(db, other_org, id=22, username="fora", role_id=9)
    await aceitar(db, fora.id)
    await _configurar(db, mundo["org"].id, mundo["espaco"].id, fora.id)

    assert await agendador.run_tick(AS_0001, session_factory=fabrica, lista=LISTA) == 0
    [linha] = await _linhas(db)
    assert linha.motivo == FALHA_SEM_PERMISSAO
    assert await _posts(db) == []


async def test_org_sem_config_ou_sem_item_ignora(db, mundo, fabrica, sem_efeitos_externos):
    org_id = mundo["org"].id
    assert await agendador.run_tick(AS_0001, session_factory=fabrica, lista=LISTA) == 0
    async with fabrica() as s:
        assert await publicar.publicar_passagem_do_dia(s, org_id, AS_0001, lista=LISTA) is None
    # Só o espaço, sem autor.
    await _configurar(db, org_id, mundo["espaco"].id, None)
    assert await agendador.run_tick(AS_0001, session_factory=fabrica, lista=LISTA) == 0

    cfg = (await db.execute(select(CommunityOrgSettings))).scalars().one()
    cfg.passagem_author_id = mundo["autor"].id
    db.add(cfg)
    await db.commit()
    depois_do_ultimo = datetime(2027, 3, 12, 3, 1, tzinfo=timezone.utc)
    sem_inicio = ListaPassagem(1, None, LISTA.itens)
    for agora, lista in ((ANTES, LISTA), (depois_do_ultimo, LISTA), (AS_0001, sem_inicio)):
        assert await agendador.run_tick(agora, session_factory=fabrica, lista=lista) == 0
    # A lista que vai no repositório tem inicio null.
    assert await agendador.run_tick(AS_0001, session_factory=fabrica) == 0
    assert await _linhas(db) == []


async def test_uma_org_falhando_nao_trava_outra(db, org, other_org, user_role, fabrica, sem_efeitos_externos):
    ruim = await _pessoa(db, org, id=23, username="ruim", role_id=user_role.id)  # sem aceite
    bom = await _pessoa(db, other_org, id=24, username="bom", role_id=user_role.id)
    await aceitar(db, bom.id)
    e1 = await _espaco(db, org, id=32, uuid="community_o1")
    e2 = await _espaco(db, other_org, id=33, uuid="community_o2")
    await _configurar(db, org.id, e1.id, ruim.id)
    await _configurar(db, other_org.id, e2.id, bom.id)

    assert await agendador.run_tick(AS_0001, session_factory=fabrica, lista=LISTA) == 1
    assert [(x.org_id, x.status) for x in await _linhas(db)] == [
        (org.id, STATUS_FALHOU), (other_org.id, STATUS_PUBLICADO)
    ]


async def test_excecao_numa_org_nao_vaza_do_tique(db, configurado, other_org, user_role, fabrica,
                                                  sem_efeitos_externos):
    bom = await _pessoa(db, other_org, id=25, username="bom2", role_id=user_role.id)
    await aceitar(db, bom.id)
    e2 = await _espaco(db, other_org, id=34, uuid="community_o3")
    await _configurar(db, other_org.id, e2.id, bom.id)
    original = publicar.publicar_passagem_do_dia

    async def quebra(s, org_id, *a, **kw):
        if org_id == configurado["org"].id:
            raise RuntimeError("banco caiu")
        return await original(s, org_id, *a, **kw)

    with patch.object(publicar, "publicar_passagem_do_dia", new=quebra):
        assert await agendador.run_tick(AS_0001, session_factory=fabrica, lista=LISTA) == 1


async def test_erro_depois_de_o_post_sair_fica_publicado(db, configurado, fabrica, sem_efeitos_externos):
    with patch("src.services.communities.discussions.notify_mentions",
               new=AsyncMock(side_effect=RuntimeError("x"))):
        assert await agendador.run_tick(AS_0001, session_factory=fabrica, lista=LISTA) == 1
    [linha] = await _linhas(db)
    [post] = await _posts(db)
    assert (linha.status, linha.discussion_id, linha.motivo) == (STATUS_PUBLICADO, post.id, None)


async def test_lista_invalida_nao_publica(db, configurado, fabrica, caplog):
    with patch.object(agendador, "carregar_lista", side_effect=ListaInvalida("ruim")):
        assert await agendador.run_tick(AS_0001, session_factory=fabrica) == 0
    assert "ruim" in caplog.text
    assert await _linhas(db) == []


async def test_agendador_so_liga_com_env(monkeypatch):
    monkeypatch.delenv("DISCIPULEI_PASSAGEM_DIA", raising=False)
    agendador.start_scheduler()
    assert agendador._task is None
    monkeypatch.setenv("DISCIPULEI_PASSAGEM_DIA", "1")
    assert agendador.passagem_dia_ligada() is True
    agendador.start_scheduler()
    try:
        assert agendador._task is not None
    finally:
        await agendador.stop_scheduler()
    assert agendador._task is None
    assert (agendador.TICK_SECONDS, agendador.STARTUP_DELAY_SECONDS) == (300, 60)


# ---------------------------------------------------------------------------
# A coluna do motivo comporta os motivos (o SQLite não confere o tamanho)
# ---------------------------------------------------------------------------


def test_motivo_cabe_na_coluna():
    largura = DailyPassagePost.__table__.c.motivo.type.length
    assert largura >= max(len(FALHA_TERMOS), len(FALHA_SEM_PERMISSAO))


def test_migracao_alarga_motivo():
    caminho = Path(__file__).resolve().parents[3] / "migrations" / "versions" / "b7d9f1a3c5e8_passagem_motivo.py"
    spec = importlib.util.spec_from_file_location("mig_b7d9f1a3c5e8", caminho)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.down_revision == "a8d0f2b4c6e9"

    def largura(conn):
        return {c["name"]: c["type"] for c in sa.inspect(conn).get_columns("daily_passage_post")}["motivo"].length

    with sa.create_engine("sqlite://").begin() as conn:
        conn.execute(sa.text("CREATE TABLE daily_passage_post (id INTEGER PRIMARY KEY, motivo VARCHAR(40))"))
        with Operations.context(MigrationContext.configure(conn)):
            mod.upgrade()
            assert largura(conn) == 120
            mod.downgrade()
            assert largura(conn) == 40
