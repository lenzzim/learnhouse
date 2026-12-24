"""Tabelas de aceite/exclusão (N60) e a coluna ``User.terms_legacy``."""

import ast
from pathlib import Path

from sqlmodel import SQLModel

from src.db import legal  # noqa: F401  (registra as tabelas no metadata)
from src.db.users import User

VERSIONS = Path(__file__).resolve().parents[3] / "migrations" / "versions"


def _alembic_heads() -> set:
    revisions, downs = set(), set()
    for path in VERSIONS.glob("*.py"):
        values = {}
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            target = None
            if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
                target, value = node.targets[0].id, node.value
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                target, value = node.target.id, node.value
            if target in ("revision", "down_revision") and value is not None:
                values[target] = ast.literal_eval(value)
        if "revision" in values:
            revisions.add(values["revision"])
            down = values.get("down_revision")
            if isinstance(down, (tuple, list)):
                downs.update(down)
            elif down:
                downs.add(down)
    return revisions - downs


def test_single_alembic_head():
    # Chain: N60 (f2b4d6e8a0c3) -> N59 (a3c5e7f9b1d2) -> N55 stage 2
    # (f9a1c3e5b7d6) -> N58 scheduled posts (b2d4f6a8c0e1) -> N58 MCP
    # (c3e5a7b9d1f2) -> birth_day (f2a4c6e8b0d1) -> WhatsApp "Sim, entrei"
    # (d4f6a8c0e2b4) -> passagem do dia (a8d0f2b4c6e9) -> motivo maior
    # (b7d9f1a3c5e8). A second head means a newly merged migration was not
    # re-chained.
    assert _alembic_heads() == {"b7d9f1a3c5e8"}


def test_tables_registered_with_user_fks():
    t = SQLModel.metadata.tables
    assert {fk.ondelete for fk in t["terms_acceptance"].foreign_keys} == {"CASCADE"}
    fks = {fk.parent.name: fk.ondelete for fk in t["account_deletion_request"].foreign_keys}
    assert fks == {"user_id": "CASCADE", "concluded_by": "SET NULL"}


async def test_terms_legacy_defaults_false(db, regular_user):
    user = await db.get(User, regular_user.id)
    assert user.terms_legacy is False
