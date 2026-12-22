"""Migração c3e5a7b9d1f2 (MCP): sobe, é idempotente e desce."""

import importlib.util
from pathlib import Path

import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

_PATH = Path(__file__).resolve().parents[3] / "migrations" / "versions" / "c3e5a7b9d1f2_mcp_assistentes.py"

TABELAS = {
    "mcp_client", "mcp_auth_request", "mcp_connection", "mcp_auth_code",
    "mcp_token", "mcp_action", "scheduled_post_image",
}


def _load():
    spec = importlib.util.spec_from_file_location("mig_c3e5a7b9d1f2", _PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _base_schema(conn):
    for ddl in (
        "CREATE TABLE user (id INTEGER PRIMARY KEY)",
        "CREATE TABLE organization (id INTEGER PRIMARY KEY)",
        "CREATE TABLE scheduled_post (id INTEGER PRIMARY KEY)",
    ):
        conn.execute(sa.text(ddl))


def _run(conn, fn):
    ctx = MigrationContext.configure(conn)
    with Operations.context(ctx):
        fn()


def _tabelas(conn):
    return set(sa.inspect(conn).get_table_names())


def test_upgrade_cria_e_e_idempotente():
    mod = _load()
    assert mod.down_revision == "b2d4f6a8c0e1"
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        _base_schema(conn)
        _run(conn, mod.upgrade)
        assert TABELAS <= _tabelas(conn)
        insp = sa.inspect(conn)
        assert "ix_mcp_action_user_action_created" in {i["name"] for i in insp.get_indexes("mcp_action")}
        fks = insp.get_foreign_keys("scheduled_post_image")
        assert fks[0]["referred_table"] == "scheduled_post"
        assert fks[0]["options"].get("ondelete") == "CASCADE"
        _run(conn, mod.upgrade)
        assert TABELAS <= _tabelas(conn)


def test_downgrade_remove_as_sete_tabelas():
    mod = _load()
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        _base_schema(conn)
        _run(conn, mod.upgrade)
        _run(conn, mod.downgrade)
        assert not (TABELAS & _tabelas(conn))
        assert {"user", "organization", "scheduled_post"} <= _tabelas(conn)
        _run(conn, mod.downgrade)
        _run(conn, mod.upgrade)
        assert TABELAS <= _tabelas(conn)
