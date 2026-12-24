"""Passagem do dia: configuração por org, registro diário e a migração a8d0f2b4c6e9."""

import importlib.util
from datetime import date
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from src.db.communities.communities import Community
from src.db.communities.membros import OrgSettingsUpdate
from src.db.passagem import STATUS_FALHOU, STATUS_PUBLICADO, DailyPassagePost
from src.services.communities import membros

_MIGRACAO = Path(__file__).resolve().parents[3] / "migrations" / "versions" / "a8d0f2b4c6e9_passagem_do_dia.py"
_COLUNAS = {"passagem_community_id", "passagem_author_id"}


async def _espaco(db, org, *, id, uuid):
    c = Community(
        id=id, org_id=org.id, name=f"Espaço {uuid}", description="", public=True,
        thumbnail_image="", community_uuid=uuid, moderation_words=[],
        creation_date="2026-11-01", update_date="2026-11-01",
    )
    db.add(c)
    await db.commit()
    await db.refresh(c)
    return c


async def _salvar(db, user, org, **campos):
    return await membros.update_org_settings(db, user, org.id, OrgSettingsUpdate(**campos))


async def test_sem_configuracao_campos_vazios(db, org, admin_user):
    s = await membros.get_org_settings(db, admin_user, org.id)
    assert s.passagem_community is None and s.passagem_author_name is None


async def test_admin_define_espaco_e_assina(db, org, admin_user):
    espaco = await _espaco(db, org, id=10, uuid="community_passagem")
    await _salvar(db, admin_user, org, passagem_community_uuid="community_passagem", passagem_author_self=True)
    s = await membros.get_org_settings(db, admin_user, org.id)
    assert s.passagem_community.community_uuid == "community_passagem"
    assert s.passagem_community.name == espaco.name
    assert s.passagem_author_name == admin_user.username
    row = await membros.get_org_settings_row(db, org.id)
    assert (row.passagem_community_id, row.passagem_author_id) == (espaco.id, admin_user.id)


async def test_none_mantem_campos(db, org, admin_user):
    await _espaco(db, org, id=10, uuid="community_passagem")
    await _salvar(db, admin_user, org, passagem_community_uuid="community_passagem", passagem_author_self=True)
    s = await _salvar(db, admin_user, org, whatsapp_men_url="")
    assert s.passagem_community.community_uuid == "community_passagem"
    assert s.passagem_author_name == admin_user.username


async def test_limpar_campos(db, org, admin_user):
    await _espaco(db, org, id=10, uuid="community_passagem")
    await _salvar(db, admin_user, org, passagem_community_uuid="community_passagem", passagem_author_self=True)
    s = await _salvar(db, admin_user, org, passagem_community_uuid="", passagem_author_self=False)
    assert s.passagem_community is None and s.passagem_author_name is None
    row = await membros.get_org_settings_row(db, org.id)
    assert row.passagem_community_id is None and row.passagem_author_id is None


async def test_espaco_de_outra_org_422(db, org, other_org, admin_user):
    await _espaco(db, other_org, id=11, uuid="community_alheia")
    for uuid in ("community_alheia", "community_inexistente"):
        with pytest.raises(HTTPException) as exc:
            await _salvar(db, admin_user, org, passagem_community_uuid=uuid)
        assert exc.value.status_code == 422
        assert exc.value.detail == "Espaço não encontrado nesta organização."


async def test_membro_comum_403(db, org, regular_user):
    with pytest.raises(HTTPException) as exc:
        await _salvar(db, regular_user, org, passagem_author_self=True)
    assert exc.value.status_code == 403


async def test_um_registro_por_org_e_dia(db, org, other_org):
    assert (STATUS_PUBLICADO, STATUS_FALHOU) == ("publicado", "falhou")
    org_id, outra_id, dia = org.id, other_org.id, date(2026, 12, 23)

    def _linha(org_id):
        return DailyPassagePost(org_id=org_id, dia=dia, ref="MRK.1.1-8", status=STATUS_PUBLICADO)

    db.add(_linha(org_id))
    db.add(_linha(outra_id))  # outra org, mesmo dia: pode
    await db.commit()
    db.add(_linha(org_id))
    with pytest.raises(IntegrityError):
        await db.commit()
    await db.rollback()


# ---------------------------------------------------------------------------
# Migração
# ---------------------------------------------------------------------------


def _load():
    spec = importlib.util.spec_from_file_location("mig_a8d0f2b4c6e9", _MIGRACAO)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _base_schema(conn):
    for ddl in (
        "CREATE TABLE user (id INTEGER PRIMARY KEY)",
        "CREATE TABLE organization (id INTEGER PRIMARY KEY)",
        "CREATE TABLE community (id INTEGER PRIMARY KEY)",
        "CREATE TABLE discussion (id INTEGER PRIMARY KEY)",
        "CREATE TABLE community_org_settings (id INTEGER PRIMARY KEY, "
        "org_id INTEGER NOT NULL REFERENCES organization(id) ON DELETE CASCADE)",
        "INSERT INTO organization (id) VALUES (1)",
        "INSERT INTO community_org_settings (id, org_id) VALUES (1, 1)",
    ):
        conn.execute(sa.text(ddl))


def _run(conn, fn):
    ctx = MigrationContext.configure(conn)
    with Operations.context(ctx):
        fn()


def _colunas(conn, tabela):
    return {c["name"] for c in sa.inspect(conn).get_columns(tabela)}


def _fks(conn, tabela):
    return {
        fk["constrained_columns"][0]: (fk["referred_table"], fk["options"].get("ondelete"))
        for fk in sa.inspect(conn).get_foreign_keys(tabela)
    }


def test_migracao_sobe_igual_ao_modelo_e_e_idempotente():
    mod = _load()
    assert mod.down_revision == "d4f6a8c0e2b4"
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        _base_schema(conn)
        _run(conn, mod.upgrade)
        _run(conn, mod.upgrade)
        assert _COLUNAS <= _colunas(conn, "community_org_settings")
        fks = _fks(conn, "community_org_settings")
        assert fks["passagem_community_id"] == ("community", "SET NULL")
        assert fks["passagem_author_id"] == ("user", "SET NULL")
        assert _colunas(conn, "daily_passage_post") == {c.name for c in DailyPassagePost.__table__.columns}
        assert _fks(conn, "daily_passage_post") == {
            "org_id": ("organization", "CASCADE"),
            "discussion_id": ("discussion", "SET NULL"),
        }
        colunas = {x["name"]: x["type"] for x in sa.inspect(conn).get_columns("daily_passage_post")}
        assert colunas["motivo"].length == DailyPassagePost.__table__.c.motivo.type.length == 120
        uniques = sa.inspect(conn).get_unique_constraints("daily_passage_post")
        assert [(u["name"], u["column_names"]) for u in uniques] == [
            ("uq_daily_passage_post_org_dia", ["org_id", "dia"])
        ]
        assert conn.execute(sa.text("SELECT COUNT(*) FROM community_org_settings")).scalar() == 1


def test_migracao_desce_e_sobe_de_novo():
    mod = _load()
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        _base_schema(conn)
        _run(conn, mod.upgrade)
        _run(conn, mod.downgrade)
        _run(conn, mod.downgrade)
        assert not sa.inspect(conn).has_table("daily_passage_post")
        assert _colunas(conn, "community_org_settings") == {"id", "org_id"}
        assert conn.execute(sa.text("SELECT COUNT(*) FROM community_org_settings")).scalar() == 1
        _run(conn, mod.upgrade)
        assert _COLUNAS <= _colunas(conn, "community_org_settings")
