"""Aceite de termos/privacidade e pedido de exclusão de conta (N60)."""

from typing import Optional

from pydantic import BaseModel, StrictInt
from sqlalchemy import Boolean, Column, ForeignKey, Integer, String
from sqlmodel import Field, SQLModel


class TermsAcceptance(SQLModel, table=True):
    """Aceite por usuário, append-only: cada aceite é uma linha nova."""

    __tablename__ = "terms_acceptance"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(
        sa_column=Column(Integer, ForeignKey("user.id", ondelete="CASCADE"), nullable=False, index=True)
    )
    terms_version: int = Field(sa_column=Column(Integer, nullable=False))
    privacy_version: int = Field(sa_column=Column(Integer, nullable=False))
    faith_consent: bool = Field(sa_column=Column(Boolean, nullable=False))
    accepted_at: str = Field(default="", sa_column=Column(String(40), nullable=False, default="", server_default=""))


class AccountDeletionRequest(SQLModel, table=True):
    """Pedido de exclusão de conta. ``status``: pending | done | canceled."""

    __tablename__ = "account_deletion_request"

    id: Optional[int] = Field(default=None, primary_key=True)
    request_uuid: str = Field(sa_column=Column(String(64), nullable=False, unique=True, index=True))
    user_id: int = Field(
        sa_column=Column(Integer, ForeignKey("user.id", ondelete="CASCADE"), nullable=False, index=True)
    )
    status: str = Field(default="pending", sa_column=Column(String(16), nullable=False, default="pending"))
    requested_at: str = Field(default="", sa_column=Column(String(40), nullable=False, default="", server_default=""))
    canceled_at: Optional[str] = Field(default=None, sa_column=Column(String(40), nullable=True))
    concluded_at: Optional[str] = Field(default=None, sa_column=Column(String(40), nullable=True))
    concluded_by: Optional[int] = Field(
        default=None, sa_column=Column(Integer, ForeignKey("user.id", ondelete="SET NULL"), nullable=True)
    )


class TermsAccept(BaseModel):
    terms_version: int
    privacy_version: int
    faith_consent: bool
    birth_month: Optional[str] = None
    birth_day: Optional[StrictInt] = None


class LegalStatusRead(BaseModel):
    state: str  # "ok" | "pending" | "blocked_age"
    needs_age: bool
    legacy: bool
    terms_version: int
    privacy_version: int
    accepted_terms_version: Optional[int] = None
    accepted_privacy_version: Optional[int] = None
    # Só nesta resposta, para a própria pessoa: nunca em perfil, Pessoas, admin ou MCP.
    birth_day_known: bool = False
    birthday: Optional[str] = None  # "MM-DD", sem ano
    # Dias do mês de nascimento guardado (para a grade do dia); o mês em si não vai.
    birth_month_days: Optional[int] = None


class BirthDayUpdate(BaseModel):
    birth_day: StrictInt


class DeletionRequestRead(BaseModel):
    request_uuid: str
    status: str
    requested_at: str
    canceled_at: Optional[str] = None
    concluded_at: Optional[str] = None


class AdminDeletionRequestRead(DeletionRequestRead):
    user_uuid: str
    username: str
    display_name: str
    email: str
    can_conclude: bool


class ConcludeDeletion(BaseModel):
    confirmation: str
