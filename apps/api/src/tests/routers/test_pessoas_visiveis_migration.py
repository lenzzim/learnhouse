"""Migração e7f9a1c3b5d4 (aceite de Pessoas visíveis): tabela de aceite e
``user.birth_month`` (Alembic ``Operations`` num SQLite)."""

import importlib.util
from pathlib import Path

import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

_PATH = Path(__file__).resolve().parents[3] / "migrations" / "versions" / "e7f9a1c3b5d4_pessoas_visiveis_aceite.py"


def _load():
    spec = importlib.util.spec_from_file_location("mig_e7f9a1c3b5d4", _PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _run(conn, fn):
    ctx = MigrationContext.configure(conn)
    with Operations.context(ctx):
        fn()


def test_migration_creates_consent_table_and_birth_month():
    mod = _load()
    assert mod.revision == "e7f9a1c3b5d4"
    assert mod.down_revision == "d5e7f9a1b3c6"
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(sa.text("CREATE TABLE user (id INTEGER PRIMARY KEY)"))
        conn.execute(sa.text("CREATE TABLE organization (id INTEGER PRIMARY KEY)"))
        _run(conn, mod.upgrade)
        insp = sa.inspect(conn)
        assert "birth_month" in {c["name"] for c in insp.get_columns("user")}
        cols = {c["name"] for c in insp.get_columns("community_profile_consent")}
        assert cols == {"id", "user_id", "org_id", "version", "accepted_at", "revoked_at"}
        uqs = insp.get_unique_constraints("community_profile_consent")
        assert any(set(u["column_names"]) == {"user_id", "org_id"} for u in uqs)
        fks = insp.get_foreign_keys("community_profile_consent")
        assert {f["referred_table"] for f in fks} == {"user", "organization"}
        assert all(f["options"].get("ondelete") == "CASCADE" for f in fks)

        _run(conn, mod.upgrade)  # idempotente

        _run(conn, mod.downgrade)
        insp = sa.inspect(conn)
        assert "community_profile_consent" not in insp.get_table_names()
        assert "birth_month" not in {c["name"] for c in insp.get_columns("user")}


_PATH2 = Path(__file__).resolve().parents[3] / "migrations" / "versions" / "f9a1c3e5b7d6_pessoas_primeiro_aceite.py"


def _load2():
    spec = importlib.util.spec_from_file_location("mig_f9a1c3e5b7d6", _PATH2)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_migration_first_accepted_at_adds_column_and_backfills():
    mod = _load2()
    assert mod.revision == "f9a1c3e5b7d6"
    assert mod.down_revision == "e7f9a1c3b5d4"
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(sa.text(
            "CREATE TABLE community_profile_consent (id INTEGER PRIMARY KEY, user_id INTEGER, "
            "org_id INTEGER, version INTEGER, accepted_at VARCHAR(40) NOT NULL DEFAULT '', "
            "revoked_at VARCHAR(40))"
        ))
        conn.execute(sa.text(
            "INSERT INTO community_profile_consent (id, user_id, org_id, version, accepted_at) "
            "VALUES (1, 1, 1, 1, '2026-01-01T00:00:00'), (2, 2, 1, 1, '')"
        ))
        _run(conn, mod.upgrade)
        cols = {c["name"] for c in sa.inspect(conn).get_columns("community_profile_consent")}
        assert "first_accepted_at" in cols
        rows = dict(conn.execute(sa.text("SELECT id, first_accepted_at FROM community_profile_consent")).all())
        assert rows[1] == "2026-01-01T00:00:00" and rows[2] is None

        _run(conn, mod.upgrade)  # idempotente
        rows = dict(conn.execute(sa.text("SELECT id, first_accepted_at FROM community_profile_consent")).all())
        assert rows[1] == "2026-01-01T00:00:00"

        _run(conn, mod.downgrade)
        cols = {c["name"] for c in sa.inspect(conn).get_columns("community_profile_consent")}
        assert "first_accepted_at" not in cols
