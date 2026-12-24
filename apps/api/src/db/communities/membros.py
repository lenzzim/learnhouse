"""Comunidade v5 (decisões N42, N44 e N45, 24/11/2026).

Tabelas novas, todas por organização:

- ``community_org_settings``: o que o admin configura para a org inteira:
  o **grupo de autores** (publica no blog e cria bate-papos), os grupos de
  usuários de Homens e Mulheres (só para *sugerir* ao admin, nunca para
  adicionar alguém) e os links dos grupos de WhatsApp.
- ``community_member_pref``: a escolha "Sou homem / Sou mulher" do passo do
  WhatsApp (N42). Visível só à própria pessoa e aos admins; não é usada para
  mais nada.
- ``saved_discussion``: posts salvos (lista "Salvos", privada).

As regras de cada espaço (quem pode publicar, comentários, "não
compartilhável") ficam em ``community.moderation_settings`` (JSON que já existe),
para não mexer na tabela ``community``.
"""

import os
from typing import List, Optional

from sqlalchemy import JSON, Boolean, Column, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlmodel import Field, SQLModel


# Grupos de WhatsApp (N42). Espaço privativo: o link só sai pela API
# autenticada, para membro da org, e só o do grupo que a pessoa escolheu.
# Nenhum link fica no código (o repositório é público): vem do painel do
# admin ou do env DISCIPULEI_WHATSAPP_HOMENS / _MULHERES, sem valor padrão.
WHATSAPP_MULHERES = "mulheres"
WHATSAPP_HOMENS = "homens"
WHATSAPP_GROUPS = (WHATSAPP_MULHERES, WHATSAPP_HOMENS)

WHATSAPP_URL_PREFIX = "https://chat.whatsapp.com/"


def default_whatsapp_url(group: str) -> str:
    """Link de reserva do grupo: env ``DISCIPULEI_WHATSAPP_<GRUPO>`` ou vazio."""
    nome = "DISCIPULEI_WHATSAPP_MULHERES" if group == WHATSAPP_MULHERES else "DISCIPULEI_WHATSAPP_HOMENS"
    return (os.environ.get(nome) or "").strip()


# Chaves das regras de cada espaço dentro de ``moderation_settings``.
POST_POLICY_ALL = "all"
POST_POLICY_GROUP = "group"
POST_POLICIES = (POST_POLICY_ALL, POST_POLICY_GROUP)


class CommunityOrgSettings(SQLModel, table=True):
    __tablename__ = "community_org_settings"
    __table_args__ = (UniqueConstraint("org_id", name="uq_community_org_settings_org"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    org_id: int = Field(
        sa_column=Column(Integer, ForeignKey("organization.id", ondelete="CASCADE"), nullable=False)
    )
    authors_usergroup_id: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, ForeignKey("usergroup.id", ondelete="SET NULL"), nullable=True),
    )
    men_usergroup_id: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, ForeignKey("usergroup.id", ondelete="SET NULL"), nullable=True),
    )
    women_usergroup_id: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, ForeignKey("usergroup.id", ondelete="SET NULL"), nullable=True),
    )
    # Agenda: grupo de organizadores de eventos (ex.: "Discípulos"). Enquanto
    # ``organizers_configured`` for False, vale o grupo chamado "Discípulos"
    # (se existir); depois que o admin salva, vale só o que ele escolheu.
    organizers_usergroup_id: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, ForeignKey("usergroup.id", ondelete="SET NULL"), nullable=True),
    )
    organizers_configured: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, default=False, server_default="false")
    )
    # Vazio = usa o env (DISCIPULEI_WHATSAPP_*); sem env, o grupo fica sem link.
    whatsapp_men_url: str = Field(
        default="", sa_column=Column(String(300), nullable=False, default="", server_default="")
    )
    whatsapp_women_url: str = Field(
        default="", sa_column=Column(String(300), nullable=False, default="", server_default="")
    )
    # Quem modera (N53): o grupo de moderadores escolhido pelo admin. Não é o
    # grupo de autores: só quem foi marcado aqui (além dos admins) vê a fila.
    # Vazio = só admins moderam.
    moderators_usergroup_id: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, ForeignKey("usergroup.id", ondelete="SET NULL"), nullable=True),
    )
    # Moderação (denunciar e bloquear). O e-mail de contato é o "contato
    # publicado" que as lojas exigem; nunca fica no código (repositório
    # público): vem só do painel. Limite 0 desliga a ocultação automática.
    moderation_contact_email: str = Field(
        default="", sa_column=Column(String(254), nullable=False, default="", server_default="")
    )
    report_auto_hide_threshold: int = Field(
        default=3, sa_column=Column(Integer, nullable=False, default=3, server_default="3")
    )
    # Termos que mandam um post/comentário para revisão (em vez de recusar).
    moderation_filter_terms: List[str] = Field(
        default_factory=list, sa_column=Column(JSON, nullable=False, default=list, server_default="[]")
    )
    # Passagem do dia: espaço que recebe o post e quem o assina. Sem os dois,
    # nada é publicado.
    passagem_community_id: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, ForeignKey("community.id", ondelete="SET NULL"), nullable=True),
    )
    passagem_author_id: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, ForeignKey("user.id", ondelete="SET NULL"), nullable=True),
    )
    creation_date: str = ""
    update_date: str = ""


class CommunityMemberPref(SQLModel, table=True):
    __tablename__ = "community_member_pref"
    __table_args__ = (UniqueConstraint("user_id", "org_id", name="uq_community_member_pref_user_org"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(sa_column=Column(Integer, ForeignKey("user.id", ondelete="CASCADE"), nullable=False))
    org_id: int = Field(
        sa_column=Column(Integer, ForeignKey("organization.id", ondelete="CASCADE"), nullable=False)
    )
    # 'homens' | 'mulheres' | None. Só a pessoa e os admins veem.
    whatsapp_group: Optional[str] = Field(default=None, sa_column=Column(String(10), nullable=True))
    # True depois que o passo único foi mostrado (escolheu ou "Agora não").
    whatsapp_prompted: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, default=False, server_default="false")
    )
    # True depois que a pessoa disse "Sim, entrei" no convite do Hoje: o convite some.
    whatsapp_joined: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, default=False, server_default="false")
    )
    creation_date: str = ""
    update_date: str = ""


class SavedDiscussion(SQLModel, table=True):
    __tablename__ = "saved_discussion"
    __table_args__ = (
        UniqueConstraint("user_id", "discussion_id", name="uq_saved_discussion"),
        Index("ix_saved_discussion_user_org", "user_id", "org_id"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(sa_column=Column(Integer, ForeignKey("user.id", ondelete="CASCADE"), nullable=False))
    discussion_id: int = Field(
        sa_column=Column(Integer, ForeignKey("discussion.id", ondelete="CASCADE"), nullable=False)
    )
    org_id: int = Field(
        sa_column=Column(Integer, ForeignKey("organization.id", ondelete="CASCADE"), nullable=False)
    )
    creation_date: str = ""


# ---------------------------------------------------------------------------
# Esquemas (nunca com e-mail; o gênero só vai para a própria pessoa e admins)
# ---------------------------------------------------------------------------


class WhatsappConfigured(SQLModel):
    """Só se cada grupo tem link (nunca o link em si)."""
    mulheres: bool = False
    homens: bool = False


class MyWhatsappRead(SQLModel):
    group: Optional[str] = None
    prompted: bool = False
    # Link só do grupo escolhido (None sem escolha ou sem link configurado).
    url: Optional[str] = None
    # O grupo escolhido tem link? False = "Em breve o link aparece aqui".
    configured: bool = False
    # A pessoa disse que entrou no grupo ("Sim, entrei").
    joined: bool = False


class MyWhatsappUpdate(SQLModel):
    # 'homens' | 'mulheres' | None (None + dismissed = "Agora não").
    group: Optional[str] = None
    dismissed: bool = False
    # "Sim, entrei": grava sem mexer no grupo. None = não mexe.
    joined: Optional[bool] = None


class CommunityConfigRead(SQLModel):
    """O que qualquer membro precisa saber para montar a interface."""
    is_author: bool = False
    can_manage_events: bool = False
    # Admins, mantenedores e grupo Equipe (autores): veem a fila de moderação.
    can_moderate: bool = False
    whatsapp: WhatsappConfigured


class UserGroupRef(SQLModel):
    usergroup_uuid: str
    name: str


class CommunityRef(SQLModel):
    community_uuid: str
    name: str


class OrgSettingsRead(SQLModel):
    authors_usergroup: Optional[UserGroupRef] = None
    men_usergroup: Optional[UserGroupRef] = None
    women_usergroup: Optional[UserGroupRef] = None
    whatsapp_men_url: str = ""
    whatsapp_women_url: str = ""
    # Reserva do env (DISCIPULEI_WHATSAPP_*), para o admin ver o que vale sem
    # link no painel. Vazio = nenhum.
    default_whatsapp_men_url: str = ""
    default_whatsapp_women_url: str = ""
    # Grupo sem link nenhum (nem painel nem env): o painel mostra um aviso.
    whatsapp_men_missing: bool = True
    whatsapp_women_missing: bool = True
    # Passagem do dia: espaço escolhido e username de quem assina.
    passagem_community: Optional[CommunityRef] = None
    passagem_author_name: Optional[str] = None


class OrgSettingsUpdate(SQLModel):
    # "" limpa; None mantém.
    authors_usergroup_uuid: Optional[str] = None
    men_usergroup_uuid: Optional[str] = None
    women_usergroup_uuid: Optional[str] = None
    whatsapp_men_url: Optional[str] = None
    whatsapp_women_url: Optional[str] = None
    # "" limpa; None mantém.
    passagem_community_uuid: Optional[str] = None
    # True = a conta que salva passa a assinar; False limpa; None mantém.
    passagem_author_self: Optional[bool] = None


class MemberWhatsappAdminRead(SQLModel):
    """Para o admin: a escolha de cada pessoa e a sugestão de grupo (N31)."""
    user_uuid: str
    username: str
    first_name: str = ""
    last_name: str = ""
    whatsapp_group: Optional[str] = None
    # Grupo de usuários sugerido (Homens/Mulheres) quando a pessoa ainda não
    # está nele. Só sugestão: a entrada continua aprovada por um líder.
    suggested_usergroup: Optional[UserGroupRef] = None
    in_suggested_group: bool = False


class ShareToggle(SQLModel):
    enabled: bool


class SharedPostRead(SQLModel):
    """O que a página pública de um post compartilhado mostra (N44)."""
    discussion_uuid: str
    community_uuid: str
    title: str
    author_name: str
    excerpt: str
    truncated: bool = True
    label: Optional[str] = None
    # N59: só com a leitura completa valendo (opção do autor, post ainda
    # compartilhável e autor ainda adulto). ``content`` é o conteúdo salvo do
    # post como está (JSON do editor ou HTML antigo); senão, ``None``.
    leitura_completa: bool = False
    content: Optional[str] = None
    creation_date: str = ""
