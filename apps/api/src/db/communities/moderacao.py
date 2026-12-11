"""Denunciar e bloquear (requisito das lojas: Apple 1.2 e política de UGC do
Google Play). Tabelas novas, todas por organização:

- ``moderation_case``: um item sob moderação (post, comentário ou perfil),
  aberto por denúncias ou pelo filtro de termos. Guarda o estado da fila e a
  última decisão (quem decidiu e quando).
- ``community_report``: uma denúncia. Uma por pessoa por item (idempotente).
  Quem denunciou nunca sai em resposta nenhuma, nem para a Equipe.
- ``moderation_action``: histórico das decisões (ocultar, descartar,
  reexibir), para auditoria.
- ``user_block``: bloqueio silencioso entre duas pessoas da org.

Nos itens, ``moderation_state`` (em ``discussion``, ``discussioncomment`` e
``community_profile``) diz se o item está fora do ar: ``review`` (filtro de
termos, até a Equipe aprovar), ``auto_hidden`` (atingiu o limite de
denúncias) ou ``hidden`` (a Equipe ocultou). ``NULL`` = visível. Ocultar
nunca apaga: reexibir só limpa o campo.
"""

from typing import Any, Dict, List, Optional

from sqlalchemy import JSON, Boolean, Column, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlmodel import Field, SQLModel


# Motivos da denúncia (a interface traduz pelo id). Os de comunidade cristã
# (golpe, proselitismo, desrespeito, ameaça, risco de se machucar e abuso de
# menores) vêm do ajuste A1 da N53.
REPORT_REASONS = (
    "spam", "scam", "offensive", "disrespect", "harassment", "threat",
    "sexual", "child_safety", "self_harm", "personal_data", "proselytism", "other",
)
# Casos graves (A2): vão para o topo da fila, com meta de 24 h, e o conteúdo
# fica retido como evidência (A7).
SEVERE_REASONS = ("child_safety", "self_harm", "threat")
REVIEW_HOURS_SEVERE = 24
REVIEW_HOURS_DEFAULT = 72
# Proteção contra denúncia combinada (A4): conta mais nova que isso não conta
# para a ocultação automática (a denúncia entra na fila do mesmo jeito).
NEW_ACCOUNT_HOURS = 24
REPORT_DETAILS_MAX = 500

TARGET_DISCUSSION = "discussion"
TARGET_COMMENT = "comment"
TARGET_PROFILE = "profile"
TARGET_TYPES = (TARGET_DISCUSSION, TARGET_COMMENT, TARGET_PROFILE)

# ``moderation_state`` dos itens.
MOD_STATE_REVIEW = "review"
MOD_STATE_AUTO_HIDDEN = "auto_hidden"
MOD_STATE_HIDDEN = "hidden"
MOD_STATES = (MOD_STATE_REVIEW, MOD_STATE_AUTO_HIDDEN, MOD_STATE_HIDDEN)

# Situação do caso na fila.
CASE_OPEN = "open"
CASE_HIDDEN = "hidden"
CASE_DISMISSED = "dismissed"
CASE_STATUSES = (CASE_OPEN, CASE_HIDDEN, CASE_DISMISSED)

CASE_SOURCE_REPORT = "report"
CASE_SOURCE_FILTER = "filter"

REPORT_OPEN = "open"
REPORT_CLOSED = "closed"

ACTION_HIDE = "hide"
ACTION_DISMISS = "dismiss"
ACTION_RESTORE = "restore"
# Registros automáticos (sem pessoa): limite de denúncias e filtro de termos.
ACTION_AUTO_HIDE = "auto_hide"
ACTION_FILTER = "filter"
MODERATOR_ACTIONS = (ACTION_HIDE, ACTION_DISMISS, ACTION_RESTORE)
# Sobre a pessoa (A6, mínimo): aviso e remoção da comunidade. Suspensão com
# prazo fica para depois.
PERSON_WARN = "warn"
PERSON_REMOVE = "remove"
PERSON_ACTIONS = (PERSON_WARN, PERSON_REMOVE)
ACTION_WARN = "warn"
ACTION_REMOVE_MEMBER = "remove_member"

DEFAULT_AUTO_HIDE_THRESHOLD = 3
AUTO_HIDE_THRESHOLD_MAX = 50
FILTER_TERMS_MAX = 500
FILTER_TERM_MAX_LEN = 100
CONTACT_EMAIL_MAX = 254


class ModerationCase(SQLModel, table=True):
    __tablename__ = "moderation_case"
    __table_args__ = (
        UniqueConstraint("target_type", "target_id", name="uq_moderation_case_target"),
        Index("ix_moderation_case_org_status", "org_id", "status"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    case_uuid: str = Field(default="", index=True)
    org_id: int = Field(
        sa_column=Column(Integer, ForeignKey("organization.id", ondelete="CASCADE"), nullable=False)
    )
    target_type: str = Field(sa_column=Column(String(12), nullable=False))
    # id do post, do comentário ou do usuário (perfil). Sem FK: aponta para
    # tabelas diferentes conforme o tipo; o service apaga o caso junto.
    target_id: int = Field(sa_column=Column(Integer, nullable=False))
    # Autor do conteúdo (ou a própria pessoa, no perfil). SET NULL: o caso
    # (e a evidência dos graves) não some se a conta for apagada.
    target_user_id: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, ForeignKey("user.id", ondelete="SET NULL"), nullable=True),
    )
    status: str = Field(
        default=CASE_OPEN, sa_column=Column(String(12), nullable=False, default=CASE_OPEN, server_default=CASE_OPEN)
    )
    flagged_by_filter: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, default=False, server_default="false")
    )
    filter_term: str = Field(
        default="", sa_column=Column(String(FILTER_TERM_MAX_LEN), nullable=False, default="", server_default="")
    )
    auto_hidden: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, default=False, server_default="false")
    )
    decision: Optional[str] = Field(default=None, sa_column=Column(String(12), nullable=True))
    decided_by: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, ForeignKey("user.id", ondelete="SET NULL"), nullable=True),
    )
    decided_at: Optional[str] = Field(default=None, sa_column=Column(String(40), nullable=True))
    # Evidência dos casos graves (A7): cópia do conteúdo e das denúncias (sem
    # quem denunciou), feita na primeira denúncia grave. Não sai da base quando
    # o autor edita ou apaga o item. Prazo de guarda: decisão do dono.
    evidence: Optional[Dict[str, Any]] = Field(default=None, sa_column=Column(JSON, nullable=True))
    creation_date: str = ""
    update_date: str = ""


class ContentReport(SQLModel, table=True):
    __tablename__ = "community_report"
    __table_args__ = (
        UniqueConstraint("reporter_id", "target_type", "target_id", name="uq_community_report_reporter_target"),
        Index("ix_community_report_case", "case_id", "status"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    report_uuid: str = Field(default="", index=True)
    org_id: int = Field(
        sa_column=Column(Integer, ForeignKey("organization.id", ondelete="CASCADE"), nullable=False)
    )
    case_id: int = Field(
        sa_column=Column(Integer, ForeignKey("moderation_case.id", ondelete="CASCADE"), nullable=False)
    )
    reporter_id: int = Field(
        sa_column=Column(Integer, ForeignKey("user.id", ondelete="CASCADE"), nullable=False)
    )
    target_type: str = Field(sa_column=Column(String(12), nullable=False))
    target_id: int = Field(sa_column=Column(Integer, nullable=False))
    reason: str = Field(sa_column=Column(String(20), nullable=False))
    details: str = Field(
        default="", sa_column=Column(String(REPORT_DETAILS_MAX), nullable=False, default="", server_default="")
    )
    status: str = Field(
        default=REPORT_OPEN,
        sa_column=Column(String(12), nullable=False, default=REPORT_OPEN, server_default=REPORT_OPEN),
    )
    creation_date: str = ""


class ModerationAction(SQLModel, table=True):
    __tablename__ = "moderation_action"
    __table_args__ = (Index("ix_moderation_action_case", "case_id"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    case_id: int = Field(
        sa_column=Column(Integer, ForeignKey("moderation_case.id", ondelete="CASCADE"), nullable=False)
    )
    # None nos registros automáticos (limite de denúncias, filtro).
    actor_id: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, ForeignKey("user.id", ondelete="SET NULL"), nullable=True),
    )
    action: str = Field(sa_column=Column(String(12), nullable=False))
    creation_date: str = ""


class UserBlock(SQLModel, table=True):
    __tablename__ = "user_block"
    __table_args__ = (
        UniqueConstraint("blocker_id", "blocked_id", "org_id", name="uq_user_block"),
        Index("ix_user_block_blocked", "blocked_id", "org_id"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    blocker_id: int = Field(sa_column=Column(Integer, ForeignKey("user.id", ondelete="CASCADE"), nullable=False))
    blocked_id: int = Field(sa_column=Column(Integer, ForeignKey("user.id", ondelete="CASCADE"), nullable=False))
    org_id: int = Field(
        sa_column=Column(Integer, ForeignKey("organization.id", ondelete="CASCADE"), nullable=False)
    )
    creation_date: str = ""


# ---------------------------------------------------------------------------
# Esquemas (nunca com e-mail de membro; nunca com quem denunciou)
# ---------------------------------------------------------------------------


class ReportCreate(SQLModel):
    target_type: str
    # discussion_uuid, comment_uuid ou user_uuid (perfil).
    target_uuid: str
    reason: str
    details: Optional[str] = None


class ReportReceived(SQLModel):
    """Sempre a mesma resposta, nova ou repetida (idempotente)."""
    received: bool = True


class PersonRef(SQLModel):
    user_uuid: str
    username: str
    first_name: str = ""
    last_name: str = ""
    avatar_image: Optional[str] = ""


class BlockedPersonRead(PersonRef):
    creation_date: str = ""


class BlockState(SQLModel):
    blocked: bool


class ModerationCaseRead(SQLModel):
    case_uuid: str
    target_type: str
    status: str
    # Estado atual do item (None = visível).
    content_state: Optional[str] = None
    flagged_by_filter: bool = False
    filter_term: str = ""
    auto_hidden: bool = False
    # Denúncias pendentes (desde a última decisão) e no total.
    pending_reports: int = 0
    total_reports: int = 0
    reasons: Dict[str, int] = {}
    # Textos livres das denúncias, sem identificação de quem escreveu.
    details: List[str] = []
    # Prévia do item, para decidir sem sair da fila.
    title: str = ""
    excerpt: str = ""
    author: Optional[PersonRef] = None
    community_uuid: str = ""
    community_name: str = ""
    discussion_uuid: str = ""
    comment_uuid: str = ""
    item_missing: bool = False
    decision: Optional[str] = None
    decided_by: Optional[PersonRef] = None
    decided_at: Optional[str] = None
    # A2: grave (menores, risco de se machucar, ameaça), prazo da meta de
    # análise (24 h graves, 72 h demais) e se já passou.
    severe: bool = False
    due_at: Optional[str] = None
    overdue: bool = False
    # A7: conteúdo retido como evidência.
    evidence_retained: bool = False
    creation_date: str = ""
    update_date: str = ""


class ModerationCaseList(SQLModel):
    cases: List[ModerationCaseRead] = []
    total: int = 0
    open_count: int = 0


class ModerationActionCreate(SQLModel):
    action: str


class PersonActionCreate(SQLModel):
    """``warn`` (aviso) ou ``remove`` (remoção da comunidade)."""
    action: str


class ModeratorsGroupRef(SQLModel):
    usergroup_uuid: str
    name: str


class ModerationSettingsRead(SQLModel):
    contact_email: str = ""
    auto_hide_threshold: int = DEFAULT_AUTO_HIDE_THRESHOLD
    filter_terms: List[str] = []
    # Grupo de moderadores (None = só admins moderam).
    moderators_usergroup: Optional[ModeratorsGroupRef] = None


class ModerationSettingsUpdate(SQLModel):
    contact_email: Optional[str] = None
    auto_hide_threshold: Optional[int] = None
    filter_terms: Optional[List[str]] = None
    # "" tira o grupo (só admins moderam); None mantém.
    moderators_usergroup_uuid: Optional[str] = None


class ModerationContactRead(SQLModel):
    """Contato publicado da moderação (público, sem login)."""
    email: Optional[str] = None
