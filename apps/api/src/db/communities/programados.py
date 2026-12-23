"""Posts programados e avisos (N58, parte 1).

Um ``ScheduledPost`` é um post (ou aviso fixado) que será publicado num espaço
em um horário futuro, pelo app ou por um assistente conectado (MCP).

Datas: ``publish_at`` é guardado em UTC, ISO com ``Z`` (``2026-12-22T10:00:00Z``),
comparável como texto. A pessoa informa o horário em Brasília
(``publish_at_local``, ``AAAA-MM-DDTHH:MM``). ``created_at``/``updated_at``
seguem a convenção do código (texto, ``str(datetime.now())``).
"""

from datetime import timedelta
from typing import Optional

from sqlalchemy import Boolean, Column, ForeignKey, Index, Integer, String, Text, false
from sqlmodel import Field, SQLModel

# As FKs precisam das tabelas registradas.
from src.db.communities import communities as _communities  # noqa: F401
from src.db.communities import discussions as _discussions  # noqa: F401
from src.db import notes as _notes  # noqa: F401


STATUS_PENDENTE = "pendente"
STATUS_PUBLICANDO = "publicando"
STATUS_PUBLICADO = "publicado"
STATUS_CANCELADO = "cancelado"
STATUS_FALHOU = "falhou"

SOURCE_TEXTO = "texto"
SOURCE_NOTA = "nota"

VIA_APP = "app"
VIA_MCP = "mcp"

MIN_ANTECEDENCIA = timedelta(minutes=5)
MAX_ANTECEDENCIA = timedelta(days=90)
AVISOS_POR_ESPACO_DIA = 3
FUSO = "America/Sao_Paulo"


class ScheduledPost(SQLModel, table=True):
    __tablename__ = "scheduled_post"
    __table_args__ = (
        Index("ix_scheduled_post_status_publish_at", "status", "publish_at"),
        Index("ix_scheduled_post_author_org_status", "author_id", "org_id", "status"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    scheduled_uuid: str = Field(sa_column=Column(String(64), nullable=False, unique=True, index=True))
    org_id: int = Field(sa_column=Column(Integer, ForeignKey("organization.id", ondelete="CASCADE"), nullable=False))
    author_id: int = Field(sa_column=Column(Integer, ForeignKey("user.id", ondelete="CASCADE"), nullable=False))
    community_id: int = Field(
        sa_column=Column(Integer, ForeignKey("community.id", ondelete="CASCADE"), nullable=False)
    )
    publish_at: str = Field(sa_column=Column(String(40), nullable=False))
    title: str = Field(default="", sa_column=Column(String(300), nullable=False, default=""))
    content: str = Field(default="", sa_column=Column(Text, nullable=False, default=""))
    # Mesmo tipo do emoji da discussão (String(50)).
    emoji: Optional[str] = Field(default=None, sa_column=Column(String(50), nullable=True))
    label: str = Field(default="", sa_column=Column(String(50), nullable=False, default=""))
    source: str = Field(default=SOURCE_TEXTO, sa_column=Column(String(10), nullable=False, default=SOURCE_TEXTO))
    note_id: Optional[int] = Field(
        default=None, sa_column=Column(Integer, ForeignKey("note.id", ondelete="SET NULL"), nullable=True)
    )
    is_aviso: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, default=False, server_default=false())
    )
    status: str = Field(
        default=STATUS_PENDENTE, sa_column=Column(String(20), nullable=False, default=STATUS_PENDENTE)
    )
    discussion_id: Optional[int] = Field(
        default=None, sa_column=Column(Integer, ForeignKey("discussion.id", ondelete="SET NULL"), nullable=True)
    )
    failure_reason: Optional[str] = Field(default=None, sa_column=Column(String(200), nullable=True))
    created_via: str = Field(default=VIA_APP, sa_column=Column(String(10), nullable=False, default=VIA_APP))
    # Sem FK nesta parte: a conexão do assistente (MCP) vem na parte 2.
    connection_id: Optional[int] = Field(default=None, sa_column=Column(Integer, nullable=True))
    created_at: str = Field(default="", sa_column=Column(String(40), nullable=False, default=""))
    updated_at: str = Field(default="", sa_column=Column(String(40), nullable=False, default=""))


class ScheduledPostCreate(SQLModel):
    title: str
    # Só o título é obrigatório (como no composer normal): texto vazio vale.
    content: Optional[str] = None
    label: str
    emoji: Optional[str] = None
    # ``AAAA-MM-DDTHH:MM`` em Brasília; None = publicar agora.
    publish_at_local: Optional[str] = None
    is_aviso: bool = False


class ScheduledPostUpdate(SQLModel):
    title: Optional[str] = None
    content: Optional[str] = None
    label: Optional[str] = None
    publish_at_local: Optional[str] = None


class ScheduledPostRead(SQLModel):
    scheduled_uuid: str
    community_uuid: str
    community_name: str
    title: str
    # Conteúdo atual (JSON do editor); só o autor lista, então é seguro devolver.
    content: Optional[str] = None
    label: str
    publish_at: str
    publish_at_local: str
    status: str
    is_aviso: bool
    source: str
    discussion_uuid: Optional[str] = None
    failure_reason: Optional[str] = None
    created_via: str
