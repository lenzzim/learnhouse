"""Passagem do dia: um registro por organização e dia do que foi publicado.

A lista de passagens fica em ``src/services/passagem/lista.json``; a tabela
guarda só o resultado do dia (nunca texto bíblico). A unicidade ``(org_id,
dia)`` garante um post por dia mesmo com várias réplicas.
"""

from datetime import date
from typing import Optional

from sqlalchemy import Column, Date, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlmodel import Field, SQLModel

STATUS_PUBLICADO = "publicado"
STATUS_FALHOU = "falhou"


class DailyPassagePost(SQLModel, table=True):
    __tablename__ = "daily_passage_post"
    __table_args__ = (UniqueConstraint("org_id", "dia", name="uq_daily_passage_post_org_dia"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    org_id: int = Field(
        sa_column=Column(Integer, ForeignKey("organization.id", ondelete="CASCADE"), nullable=False)
    )
    # Dia de Brasília (America/Sao_Paulo).
    dia: date = Field(sa_column=Column(Date, nullable=False))
    ref: str = Field(sa_column=Column(String(40), nullable=False))
    # A pergunta que foi para o post: o cartão lê daqui, não da lista.
    pergunta: str = Field(default="", sa_column=Column(Text, nullable=False, server_default=""))
    discussion_id: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, ForeignKey("discussion.id", ondelete="SET NULL"), nullable=True),
    )
    # STATUS_PUBLICADO | STATUS_FALHOU
    status: str = Field(sa_column=Column(String(12), nullable=False))
    # Só quando falhou.
    motivo: Optional[str] = Field(default=None, sa_column=Column(String(120), nullable=True))
    created_at: str = ""
