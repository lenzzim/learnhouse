"""Modelos e configuração do MCP (N58, parte 2, Task 1)."""

import hashlib
from datetime import datetime

import pytest
from sqlalchemy.exc import IntegrityError
from sqlmodel import select

from src.db.communities.communities import Community
from src.db.communities.programados import ScheduledPost
from src.db.mcp import (
    McpAction,
    McpAuthCode,
    McpAuthRequest,
    McpClient,
    McpConnection,
    McpToken,
    ScheduledPostImage,
)
from src.services.mcp import config


def _now() -> str:
    return datetime.utcnow().isoformat() + "Z"


async def _conexao(db, org, user, uuid="conn_1") -> McpConnection:
    c = McpConnection(
        connection_uuid=uuid, user_id=user.id, org_id=org.id, client_id="cli_1",
        client_name="Assistente", redirect_host="app.exemplo.test",
        scopes=["posts.meus"], created_at=_now(),
    )
    db.add(c)
    await db.commit()
    await db.refresh(c)
    return c


async def test_client_roundtrip_e_client_id_unico(db):
    db.add(McpClient(client_id="cli_1", client_info={"redirect_uris": ["https://app.exemplo.test/cb"]}, created_at=_now()))
    await db.commit()
    row = (await db.exec(select(McpClient))).one()
    assert row.client_info["redirect_uris"] == ["https://app.exemplo.test/cb"]
    db.add(McpClient(client_id="cli_1", client_info={}, created_at=_now()))
    with pytest.raises(IntegrityError):
        await db.commit()
    await db.rollback()


async def test_auth_request_roundtrip(db):
    db.add(McpAuthRequest(
        request_uuid="req_1", client_id="cli_1",
        params={"redirect_uri": "https://app.exemplo.test/cb", "scopes": ["posts.meus"]},
        expires_at=_now(),
    ))
    await db.commit()
    row = (await db.exec(select(McpAuthRequest))).one()
    assert row.params["scopes"] == ["posts.meus"]
    assert row.used_at is None


async def test_connection_roundtrip(db, org, admin_user):
    c = await _conexao(db, org, admin_user)
    assert c.scopes == ["posts.meus"]
    assert c.revoked_at is None and c.revoked_reason is None and c.last_used_at is None


async def test_auth_code_roundtrip(db, org, admin_user):
    c = await _conexao(db, org, admin_user)
    db.add(McpAuthCode(
        code_hash="h" * 64, connection_id=c.id, client_id="cli_1",
        redirect_uri="https://app.exemplo.test/cb", redirect_uri_provided_explicitly=True,
        code_challenge="abc", scopes=["posts.meus"], resource=None, expires_at=_now(),
    ))
    await db.commit()
    row = (await db.exec(select(McpAuthCode))).one()
    assert row.redirect_uri_provided_explicitly is True
    assert row.used_at is None


async def test_token_roundtrip_e_hash_unico(db, org, admin_user):
    c = await _conexao(db, org, admin_user)
    db.add(McpToken(
        token_hash="t" * 64, kind="acesso", connection_id=c.id, client_id="cli_1",
        scopes=["posts.meus"], resource=None, expires_at=_now(),
    ))
    await db.commit()
    row = (await db.exec(select(McpToken))).one()
    assert row.kind == "acesso" and row.revoked_at is None
    db.add(McpToken(
        token_hash="t" * 64, kind="renovacao", connection_id=c.id, client_id="cli_1",
        scopes=[], expires_at=_now(),
    ))
    with pytest.raises(IntegrityError):
        await db.commit()
    await db.rollback()


async def test_action_roundtrip(db, org, admin_user):
    c = await _conexao(db, org, admin_user)
    db.add(McpAction(
        connection_id=c.id, user_id=admin_user.id, org_id=org.id,
        action="publicar", target_uuid="disc_1", created_at=_now(),
    ))
    await db.commit()
    row = (await db.exec(select(McpAction))).one()
    assert row.action == "publicar" and row.target_uuid == "disc_1"
    idx = {i.name for i in McpAction.__table__.indexes}
    assert "ix_mcp_action_user_action_created" in idx


async def test_scheduled_post_image_roundtrip(db, org, admin_user):
    comm = Community(
        community_uuid="community_mcp", org_id=org.id, name="Geral",
        creation_date=str(datetime.now()), update_date=str(datetime.now()),
    )
    db.add(comm)
    await db.commit()
    await db.refresh(comm)
    sp = ScheduledPost(
        scheduled_uuid="scheduled_mcp", org_id=org.id, author_id=admin_user.id,
        community_id=comm.id, publish_at="2026-12-22T10:00:00Z",
        created_at=str(datetime.now()), updated_at=str(datetime.now()),
    )
    db.add(sp)
    await db.commit()
    await db.refresh(sp)
    db.add(ScheduledPostImage(
        scheduled_post_id=sp.id, storage_key="chave/exemplo.png", mime="image/png", size=10, created_at=_now(),
    ))
    await db.commit()
    row = (await db.exec(select(ScheduledPostImage))).one()
    assert row.scheduled_post_id == sp.id and row.mime == "image/png"
    fk = list(ScheduledPostImage.__table__.c.scheduled_post_id.foreign_keys)[0]
    assert fk.ondelete == "CASCADE"


def test_hash_token_e_sha256_hex():
    assert config.hash_token("x") == hashlib.sha256(b"x").hexdigest()


def test_constantes():
    assert config.ESCOPOS == ("caderno.ler", "posts.meus", "posts.publicar", "avisos.publicar")
    assert config.ACESSO_TTL == 3600
    assert config.RENOVACAO_TTL == 30 * 86400
    assert config.CODIGO_TTL == 300
    assert config.PEDIDO_TTL == 600
    assert config.LIMITE_PUBLICACOES_DIA == 20
    assert config.LIMITE_IMAGENS_DIA == 10
    assert config.LIMITE_CHAMADAS_MINUTO == 60
    assert config.IMAGEM_MAX_BYTES == 5 * 1024 * 1024
    assert config.TEXTO_CONECTAR_E_RASCUNHO is True


def test_mcp_desligado_por_padrao(monkeypatch):
    monkeypatch.delenv("DISCIPULEI_MCP", raising=False)
    monkeypatch.delenv("DISCIPULEI_PUBLIC_URL", raising=False)
    assert config.url_publica() is None
    assert config.mcp_ligado() is False


def test_mcp_exige_flag_e_url(monkeypatch):
    monkeypatch.setenv("DISCIPULEI_MCP", "1")
    monkeypatch.delenv("DISCIPULEI_PUBLIC_URL", raising=False)
    assert config.mcp_ligado() is False
    monkeypatch.setenv("DISCIPULEI_PUBLIC_URL", "")
    assert config.url_publica() is None and config.mcp_ligado() is False
    monkeypatch.setenv("DISCIPULEI_PUBLIC_URL", "https://app.exemplo.test/")
    assert config.url_publica() == "https://app.exemplo.test"
    assert config.mcp_ligado() is True
    monkeypatch.setenv("DISCIPULEI_MCP", "0")
    assert config.mcp_ligado() is False
