"""Migração N59: colunas de área em ``community`` e ``discussion.leitura_completa_publica``."""

import importlib.util
from pathlib import Path

import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

_PATH = Path(__file__).resolve().parents[3] / "migrations" / "versions" / "a3c5e7f9b1d2_n59_areas_leitura_completa.py"


def _load():
    spec = importlib.util.spec_from_file_location("mig_n59", _PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _run(conn, fn):
    with Operations.context(MigrationContext.configure(conn)):
        fn()


def test_migration_cria_colunas_n59():
    mod = _load()
    assert mod.revision == "a3c5e7f9b1d2"
    assert mod.down_revision == "e7f9a1c3b5d4"
    engine = sa.create_engine("sqlite://")
    novas = {"secao", "ordem", "frase", "icone", "cor"}
    with engine.begin() as conn:
        conn.execute(sa.text("CREATE TABLE community (id INTEGER PRIMARY KEY)"))
        conn.execute(sa.text("CREATE TABLE discussion (id INTEGER PRIMARY KEY)"))
        conn.execute(sa.text("INSERT INTO discussion (id) VALUES (1)"))
        _run(conn, mod.upgrade)
        insp = sa.inspect(conn)
        assert novas <= {c["name"] for c in insp.get_columns("community")}
        assert "leitura_completa_publica" in {c["name"] for c in insp.get_columns("discussion")}
        assert conn.execute(sa.text("SELECT leitura_completa_publica FROM discussion")).scalar() in (0, False)

        _run(conn, mod.upgrade)  # idempotente

        _run(conn, mod.downgrade)
        insp = sa.inspect(conn)
        assert not novas & {c["name"] for c in insp.get_columns("community")}
        assert "leitura_completa_publica" not in {c["name"] for c in insp.get_columns("discussion")}
        _run(conn, mod.downgrade)  # idempotente
