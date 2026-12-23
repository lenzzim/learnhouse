from typing import Optional
from sqlalchemy import Column, ForeignKey, Integer, Text, Boolean, String, Index
from sqlmodel import Field, SQLModel
from src.db.users import UserReadAuthor


# Available discussion labels
# Discipulei: categorias do fórum devocional (espelha DISCUSSION_LABELS em
# apps/web/services/communities/discussions.ts). Só estas são oferecidas.
DISCUSSION_LABELS = [
# Tipos de post (decisão N39): pergunta, culto, testemunho, oração e estudo,
# além de devocional, aviso e geral, que já existiam. O "tipo de post" é este
# campo ``label`` (um só campo, para não ter rótulo e tipo competindo).
    {"id": "devocional", "name": "Devocional", "color": "#8fb8ea", "icon": "BookOpen"},
    {"id": "estudo", "name": "Estudo", "color": "#a3a19c", "icon": "Notebook"},
    {"id": "culto", "name": "Anotação de culto", "color": "#a3a19c", "icon": "Church"},
    {"id": "testemunho", "name": "Testemunho", "color": "#b9a6ec", "icon": "Sparkles"},
    {"id": "oracao", "name": "Pedido de oração", "color": "#e5978f", "icon": "HandHeart"},
    {"id": "question", "name": "Pergunta", "color": "#a3a19c", "icon": "HelpCircle"},
    {"id": "announcement", "name": "Aviso", "color": "#8a877f", "icon": "Megaphone"},
    {"id": "general", "name": "Geral", "color": "#7d7b75", "icon": "MessageSquare"},
]

# Rótulos do upstream que não são mais oferecidos, mas continuam válidos para
# que posts antigos (e edições deles) não sejam reclassificados como "general".
LEGACY_DISCUSSION_LABELS = [
    {"id": "idea", "name": "Ideas", "color": "#a3a19c", "icon": "Lightbulb"},
    {"id": "showcase", "name": "Show and Tell", "color": "#a3a19c", "icon": "Star"},
]

# Caderno privado (decisão N30): 'private' = só o autor vê.
DISCUSSION_VISIBILITY_PUBLIC = "public"
DISCUSSION_VISIBILITY_PRIVATE = "private"
DISCUSSION_VISIBILITIES = (DISCUSSION_VISIBILITY_PUBLIC, DISCUSSION_VISIBILITY_PRIVATE)


class DiscussionBase(SQLModel):
    title: str
    content: Optional[str] = Field(default=None, sa_column=Column(Text))
    label: Optional[str] = Field(default="general", sa_column=Column(String(50)))
    emoji: Optional[str] = Field(default=None, sa_column=Column(String(50)))


class Discussion(DiscussionBase, table=True):
    __table_args__ = (
        Index("ix_discussion_community_id", "community_id"),
        # "Meu caderno" lista por autor + visibilidade.
        Index("ix_discussion_author_visibility", "author_id", "visibility"),
    )
    id: Optional[int] = Field(default=None, primary_key=True)
    community_id: int = Field(
        sa_column=Column(Integer, ForeignKey("community.id", ondelete="CASCADE"))
    )
    org_id: int = Field(
        sa_column=Column(Integer, ForeignKey("organization.id", ondelete="CASCADE"))
    )
    author_id: int = Field(
        sa_column=Column(Integer, ForeignKey("user.id", ondelete="CASCADE"))
    )
    discussion_uuid: str = Field(default="", index=True)
    upvote_count: int = 0
    edit_count: int = 0
    is_pinned: bool = Field(default=False, sa_column=Column(Boolean, default=False))
    is_locked: bool = Field(default=False, sa_column=Column(Boolean, default=False))
    # 'public' | 'private'. server_default mantém linhas antigas públicas.
    visibility: str = Field(
        default=DISCUSSION_VISIBILITY_PUBLIC,
        sa_column=Column(
            String(20),
            nullable=False,
            default=DISCUSSION_VISIBILITY_PUBLIC,
            server_default=DISCUSSION_VISIBILITY_PUBLIC,
        ),
    )
    # Resposta útil (só em perguntas): id do comentário marcado pelo autor ou
    # por admin/mantenedor. Sem FK de propósito (discussioncomment já aponta
    # para discussion; a FK circular complicaria o create_all); ao apagar o
    # comentário, o service limpa este campo.
    accepted_comment_id: Optional[int] = Field(default=None, sa_column=Column(Integer, nullable=True))
    # Compartilhar fora da comunidade (N44): o autor pode desligar no próprio post.
    share_disabled: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, default=False, server_default="false")
    )
    # N59: o autor libera a leitura completa do post na página pública /p/.
    leitura_completa_publica: bool = Field(
        default=False, sa_column=Column(Boolean, nullable=False, default=False, server_default="false")
    )
    # Moderação (denúncias e filtro de termos): NULL = visível; ``review``,
    # ``auto_hidden`` ou ``hidden`` = fora do ar para todos, menos o autor e a
    # Equipe (ver ``src/db/communities/moderacao.py``). Ocultar nunca apaga.
    moderation_state: Optional[str] = Field(default=None, sa_column=Column(String(20), nullable=True))
    creation_date: str = ""
    update_date: str = ""


class DiscussionCreate(SQLModel):
    title: str
    content: Optional[str] = None
    label: Optional[str] = "general"
    emoji: Optional[str] = None
    visibility: Optional[str] = DISCUSSION_VISIBILITY_PUBLIC
    community_id: int = Field(default=None, foreign_key="community.id")
    org_id: int = Field(default=None, foreign_key="organization.id")
    author_id: int = Field(default=None, foreign_key="user.id")


class DiscussionUpdate(SQLModel):
    title: Optional[str] = None
    content: Optional[str] = None
    label: Optional[str] = None
    emoji: Optional[str] = None
    # Só o autor pode trocar; validado no service.
    visibility: Optional[str] = None


class DiscussionVisibilityUpdate(SQLModel):
    visibility: str


class DiscussionPinUpdate(SQLModel):
    is_pinned: bool


class DiscussionLockUpdate(SQLModel):
    is_locked: bool


class DiscussionRead(SQLModel):
    id: int
    title: str
    content: Optional[str] = None
    label: Optional[str] = "general"
    emoji: Optional[str] = None
    community_id: int = Field(default=None, foreign_key="community.id")
    org_id: int = Field(default=None, foreign_key="organization.id")
    author_id: int = Field(default=None, foreign_key="user.id")
    discussion_uuid: str
    upvote_count: int
    edit_count: int = 0
    is_pinned: bool = False
    is_locked: bool = False
    visibility: str = DISCUSSION_VISIBILITY_PUBLIC
    # Só o uuid do comentário sai no JSON (o id numérico é interno). Preenchido
    # na leitura de uma discussão (``get_discussion``).
    accepted_comment_uuid: Optional[str] = None
    share_disabled: bool = False
    # Contagem de comentários na lista do espaço (evita N+1 no front).
    comment_count: Optional[int] = None
    # Só chega preenchido para o autor e para a Equipe (os demais nem recebem
    # o item enquanto ele estiver fora do ar).
    moderation_state: Optional[str] = None
    creation_date: str
    update_date: str


class DiscussionReadWithAuthor(DiscussionRead):
    author: Optional[UserReadAuthor] = None


class DiscussionReadWithVoteStatus(DiscussionReadWithAuthor):
    has_voted: bool = False


class NotebookDiscussionRead(DiscussionReadWithVoteStatus):
    """Item do "Meu caderno": carrega a comunidade para o link na UI."""
    community_uuid: str = ""
    community_name: str = ""


class DiscussionLabelInfo(SQLModel):
    id: str
    name: str
    color: str
    icon: str
