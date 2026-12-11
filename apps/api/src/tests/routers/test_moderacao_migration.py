"""Migração b3e5d7f9a1c4 (denunciar e bloquear): sobe, é idempotente, desce
e volta a subir (Alembic ``Operations`` num SQLite)."""

import importlib.util
from pathlib import Path

import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

_PATH = Path(__file__).resolve().parents[3] / "migrations" / "versions" / "b3e5d7f9a1c4_moderacao_denuncia_bloqueio.py"

_TABELAS = {"moderation_case", "community_report", "moderation_action", "user_block"}


def _load():
    spec = importlib.util.spec_from_file_location("mig_b3e5d7f9a1c4", _PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _run(conn, fn):
    ctx = MigrationContext.configure(conn)
    with Operations.context(ctx):
        fn()


def _cols(conn, table):
    return {c["name"] for c in sa.inspect(conn).get_columns(table)}


def test_upgrade_downgrade_roundtrip():
    mod = _load()
    assert mod.revision == "b3e5d7f9a1c4"
    assert mod.down_revision == "a7c9e1f3b5d2"
    engine = sa.create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(sa.text("CREATE TABLE organization (id INTEGER PRIMARY KEY)"))
        conn.execute(sa.text("CREATE TABLE user (id INTEGER PRIMARY KEY)"))
        conn.execute(sa.text("CREATE TABLE usergroup (id INTEGER PRIMARY KEY)"))
        conn.execute(sa.text("CREATE TABLE discussion (id INTEGER PRIMARY KEY, title VARCHAR)"))
        conn.execute(sa.text("CREATE TABLE discussioncomment (id INTEGER PRIMARY KEY, content TEXT)"))
        conn.execute(sa.text("CREATE TABLE community_profile (id INTEGER PRIMARY KEY, bio VARCHAR)"))
        conn.execute(sa.text("CREATE TABLE community_org_settings (id INTEGER PRIMARY KEY, org_id INTEGER)"))
        conn.execute(sa.text("INSERT INTO organization (id) VALUES (1)"))
        conn.execute(sa.text("INSERT INTO user (id) VALUES (1), (2)"))
        conn.execute(sa.text("INSERT INTO discussion (id, title) VALUES (1, 'Post')"))
        conn.execute(sa.text("INSERT INTO community_org_settings (id, org_id) VALUES (1, 1)"))

        _run(conn, mod.upgrade)
        insp = sa.inspect(conn)
        assert _TABELAS <= set(insp.get_table_names())
        for table in ("discussion", "discussioncomment", "community_profile"):
            assert "moderation_state" in _cols(conn, table)
        assert {"moderation_contact_email", "report_auto_hide_threshold", "moderation_filter_terms"} <= _cols(
            conn, "community_org_settings"
        )
        # Padrões: e-mail vazio (nunca no código), limite 3, lista vazia.
        row = conn.execute(sa.text(
            "SELECT moderation_contact_email, report_auto_hide_threshold, moderation_filter_terms "
            "FROM community_org_settings"
        )).one()
        assert row[0] == "" and row[1] == 3 and row[2] in ("[]", [])
        # Grupo de moderadores (vazio = só admins) e evidência dos casos graves.
        assert "moderators_usergroup_id" in _cols(conn, "community_org_settings")
        assert conn.execute(sa.text("SELECT moderators_usergroup_id FROM community_org_settings")).scalar() is None
        assert "evidence" in _cols(conn, "moderation_case")
        # Apagar a conta do autor não apaga o caso (nem a evidência).
        fk_autor = [fk for fk in insp.get_foreign_keys("moderation_case") if fk["constrained_columns"] == ["target_user_id"]]
        assert fk_autor and fk_autor[0]["options"].get("ondelete") == "SET NULL"
        assert conn.execute(sa.text("SELECT moderation_state FROM discussion")).scalar() is None
        uniques = {u["name"] for u in insp.get_unique_constraints("community_report")}
        assert "uq_community_report_reporter_target" in uniques
        assert "ix_community_report_case" in {i["name"] for i in insp.get_indexes("community_report")}

        conn.execute(sa.text(
            "INSERT INTO moderation_case (case_uuid, org_id, target_type, target_id, status) "
            "VALUES ('modcase_1', 1, 'discussion', 1, 'open')"
        ))
        conn.execute(sa.text(
            "INSERT INTO community_report (report_uuid, org_id, case_id, reporter_id, target_type, target_id, reason) "
            "VALUES ('report_1', 1, 1, 2, 'discussion', 1, 'spam')"
        ))

        _run(conn, mod.upgrade)  # idempotente
        assert conn.execute(sa.text("SELECT COUNT(*) FROM community_report")).scalar() == 1

        _run(conn, mod.downgrade)
        insp = sa.inspect(conn)
        assert not (_TABELAS & set(insp.get_table_names()))
        for table in ("discussion", "discussioncomment", "community_profile"):
            assert "moderation_state" not in _cols(conn, table)
        assert "moderation_contact_email" not in _cols(conn, "community_org_settings")
        assert "moderators_usergroup_id" not in _cols(conn, "community_org_settings")
        # Os posts continuam lá.
        assert conn.execute(sa.text("SELECT COUNT(*) FROM discussion")).scalar() == 1

        _run(conn, mod.downgrade)  # descer de novo é inofensivo
        _run(conn, mod.upgrade)
        assert _TABELAS <= set(sa.inspect(conn).get_table_names())
