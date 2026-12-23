"""Migração b2d4f6a8c0e1 (posts programados): sobe, é idempotente e desce.

Roda a migração de verdade (Alembic ``Operations``) num SQLite com as tabelas
anteriores mínimas.
"""

import importlib.util
from pathlib import Path

import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

_PATH = Path(__file__).resolve().parents[3] / "migrations" / "versions" / "b2d4f6a8c0e1_posts_programados.py"


def _load():
    spec = importlib.util.spec_from_file_location("mig_b2d4f6a8c0e1", _PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _base_schema(conn):
    for ddl in (
        "CREATE TABLE user (id INTEGER PRIMARY KEY)",
        "CREATE TABLE organization (id INTEGER PRIMARY KEY)",
        "CREATE TABLE community (id INTEGER PRIMARY KEY)",
        "CREATE TABLE note (id INTEGER PRIMARY KEY)",
        "CREATE TABLE discussion (id INTEGER PRIMARY KEY)",
        "CREATE TABLE community_notification (id INTEGER PRIMARY KEY, kind VARCHAR(20) NOT NULL)",
        "INSERT INTO community_notification (id, kind) VALUES (1, 'mention')",
    ):
        conn.execute(sa.text(ddl))


def _run(conn, fn):
    ctx = MigrationContext.configure(conn)
    with Operations.context(ctx):
        fn()


def _notif_cols(conn):
    return {c["name"] for c in sa.inspect(conn).get_columns("community_notification")}


def test_upgrade_cria_tabela_e_coluna():
    mod = _load()
    assert mod.down_revision == "f9a1c3e5b7d6"
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        _base_schema(conn)
        _run(conn, mod.upgrade)
        insp = sa.inspect(conn)
        assert "scheduled_post" in insp.get_table_names()
        assert "scheduled_post_id" in _notif_cols(conn)
        cols = {c["name"]: c for c in insp.get_columns("scheduled_post")}
        assert cols["emoji"]["nullable"] is True
        assert cols["emoji"]["type"].length == 50
        idx = {i["name"] for i in insp.get_indexes("scheduled_post")}
        assert {
            "ix_scheduled_post_scheduled_uuid",
            "ix_scheduled_post_status_publish_at",
            "ix_scheduled_post_author_org_status",
        } <= idx

        # idempotente: rodar de novo não quebra
        _run(conn, mod.upgrade)
        assert "scheduled_post_id" in _notif_cols(conn)
        # dados anteriores intactos
        assert conn.execute(sa.text("SELECT kind FROM community_notification WHERE id = 1")).scalar() == "mention"


def test_downgrade_remove():
    mod = _load()
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        _base_schema(conn)
        _run(conn, mod.upgrade)
        _run(conn, mod.downgrade)
        assert "scheduled_post" not in sa.inspect(conn).get_table_names()
        assert "scheduled_post_id" not in _notif_cols(conn)
        assert conn.execute(sa.text("SELECT kind FROM community_notification WHERE id = 1")).scalar() == "mention"

        # descer de novo é inofensivo; subir de novo funciona
        _run(conn, mod.downgrade)
        _run(conn, mod.upgrade)
        assert "scheduled_post" in sa.inspect(conn).get_table_names()
