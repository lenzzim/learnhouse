"""Modelos do MCP do Discipulei (N58, parte 2).

Tokens, códigos e segredos são guardados só como hash SHA-256. Datas em texto
UTC ISO (``2026-12-22T10:00:00Z``), comparáveis como texto.
"""

from typing import Any, List, Optional

from sqlalchemy import JSON, Boolean, Column, ForeignKey, Index, Integer, String, Text
from sqlmodel import Field, SQLModel

# A FK de ``scheduled_post_image.scheduled_post_id`` precisa da tabela registrada.
from src.db.communities import programados as _programados  # noqa: F401

REVOGADO_USUARIO = "usuario"
REVOGADO_INELEGIVEL = "inelegivel"
REVOGADO_REUSO = "reuso_renovacao"

TOKEN_ACESSO = "acesso"
TOKEN_RENOVACAO = "renovacao"


class McpClient(SQLModel, table=True):
    __tablename__ = "mcp_client"

    id: Optional[int] = Field(default=None, primary_key=True)
    client_id: str = Field(sa_column=Column(String(100), nullable=False, unique=True))
    # JSON como o SDK entrega (cadastro dinâmico).
    client_info: Any = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    created_at: str = Field(default="", sa_column=Column(String(40), nullable=False, default=""))


class McpAuthRequest(SQLModel, table=True):
    __tablename__ = "mcp_auth_request"

    id: Optional[int] = Field(default=None, primary_key=True)
    request_uuid: str = Field(sa_column=Column(String(64), nullable=False, unique=True))
    client_id: str = Field(sa_column=Column(String(100), nullable=False))
    # redirect_uri, redirect_uri_provided_explicitly, state, code_challenge, scopes, resource
    params: Any = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    expires_at: str = Field(sa_column=Column(String(40), nullable=False))
    used_at: Optional[str] = Field(default=None, sa_column=Column(String(40), nullable=True))


class McpConnection(SQLModel, table=True):
    __tablename__ = "mcp_connection"

    id: Optional[int] = Field(default=None, primary_key=True)
    connection_uuid: str = Field(sa_column=Column(String(64), nullable=False, unique=True))
    user_id: int = Field(sa_column=Column(Integer, ForeignKey("user.id", ondelete="CASCADE"), nullable=False))
    org_id: int = Field(sa_column=Column(Integer, ForeignKey("organization.id", ondelete="CASCADE"), nullable=False))
    client_id: str = Field(sa_column=Column(String(100), nullable=False))
    # Nome informado pelo cliente: não confiável.
    client_name: str = Field(default="", sa_column=Column(String(120), nullable=False, default=""))
    redirect_host: str = Field(default="", sa_column=Column(String(255), nullable=False, default=""))
    scopes: List[str] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    created_at: str = Field(default="", sa_column=Column(String(40), nullable=False, default=""))
    last_used_at: Optional[str] = Field(default=None, sa_column=Column(String(40), nullable=True))
    revoked_at: Optional[str] = Field(default=None, sa_column=Column(String(40), nullable=True))
    # usuario | inelegivel | reuso_renovacao
    revoked_reason: Optional[str] = Field(default=None, sa_column=Column(String(20), nullable=True))


class McpAuthCode(SQLModel, table=True):
    __tablename__ = "mcp_auth_code"

    id: Optional[int] = Field(default=None, primary_key=True)
    code_hash: str = Field(sa_column=Column(String(64), nullable=False, unique=True))
    connection_id: int = Field(
        sa_column=Column(Integer, ForeignKey("mcp_connection.id", ondelete="CASCADE"), nullable=False)
    )
    client_id: str = Field(sa_column=Column(String(100), nullable=False))
    redirect_uri: str = Field(sa_column=Column(Text, nullable=False))
    redirect_uri_provided_explicitly: bool = Field(
        default=True, sa_column=Column(Boolean, nullable=False, default=True)
    )
    code_challenge: str = Field(sa_column=Column(String(200), nullable=False))
    scopes: List[str] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    resource: Optional[str] = Field(default=None, sa_column=Column(Text, nullable=True))
    expires_at: str = Field(sa_column=Column(String(40), nullable=False))
    used_at: Optional[str] = Field(default=None, sa_column=Column(String(40), nullable=True))


class McpToken(SQLModel, table=True):
    __tablename__ = "mcp_token"

    id: Optional[int] = Field(default=None, primary_key=True)
    token_hash: str = Field(sa_column=Column(String(64), nullable=False, unique=True))
    # acesso | renovacao
    kind: str = Field(sa_column=Column(String(10), nullable=False))
    connection_id: int = Field(
        sa_column=Column(Integer, ForeignKey("mcp_connection.id", ondelete="CASCADE"), nullable=False)
    )
    client_id: str = Field(sa_column=Column(String(100), nullable=False))
    scopes: List[str] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    resource: Optional[str] = Field(default=None, sa_column=Column(Text, nullable=True))
    expires_at: str = Field(sa_column=Column(String(40), nullable=False))
    revoked_at: Optional[str] = Field(default=None, sa_column=Column(String(40), nullable=True))


class McpAction(SQLModel, table=True):
    """Registro das ações feitas por assistentes (limites diários e auditoria)."""

    __tablename__ = "mcp_action"
    __table_args__ = (Index("ix_mcp_action_user_action_created", "user_id", "action", "created_at"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    connection_id: int = Field(
        sa_column=Column(Integer, ForeignKey("mcp_connection.id", ondelete="CASCADE"), nullable=False)
    )
    user_id: int = Field(sa_column=Column(Integer, nullable=False))
    org_id: int = Field(sa_column=Column(Integer, nullable=False))
    # publicar, agendar, aviso, editar_post, editar_programado, cancelar_programado, imagem,
    # despublicar_post (despublicar_post_fixado se estava fixado), republicar_post
    action: str = Field(sa_column=Column(String(30), nullable=False))
    target_uuid: Optional[str] = Field(default=None, sa_column=Column(String(64), nullable=True))
    created_at: str = Field(default="", sa_column=Column(String(40), nullable=False, default=""))


class ScheduledPostImage(SQLModel, table=True):
    __tablename__ = "scheduled_post_image"

    id: Optional[int] = Field(default=None, primary_key=True)
    scheduled_post_id: int = Field(
        sa_column=Column(Integer, ForeignKey("scheduled_post.id", ondelete="CASCADE"), nullable=False)
    )
    storage_key: str = Field(sa_column=Column(String(300), nullable=False))
    mime: str = Field(sa_column=Column(String(30), nullable=False))
    size: int = Field(sa_column=Column(Integer, nullable=False))
    created_at: str = Field(default="", sa_column=Column(String(40), nullable=False, default=""))
