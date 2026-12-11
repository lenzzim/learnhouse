"""Caderno Bíblico: notas pessoais, separadas das discussions.

Toda nota pertence a UMA pessoa (``user_id``) dentro de uma org. Nenhum papel
(admin, moderador) lê notas de outra pessoa — fé é dado sensível (LGPD art.
11). O compartilhamento é por token (``note_share``, guardado só como hash) ou
por cópia publicada numa comunidade (``published_discussion_id``).

Datas são strings ISO-8601 em UTC (convenção do repo); ``tcd_date`` é
``YYYY-MM-DD`` e só existe nas notas do tipo TCD (Tempo com Deus).
"""

from typing import List, Optional

from pydantic import BaseModel
from sqlalchemy import (
    JSON,
    BigInteger,
    Column,
    ForeignKey,
    Index,
    Integer,
    PrimaryKeyConstraint,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel


NOTE_KIND_NOTE = "note"
NOTE_KIND_TCD = "tcd"
NOTE_KIND_STUDY = "study"
NOTE_KINDS = (NOTE_KIND_NOTE, NOTE_KIND_TCD, NOTE_KIND_STUDY)

NOTE_VISIBILITY_PRIVATE = "private"
NOTE_VISIBILITY_LINK = "link"
NOTE_VISIBILITY_COMMUNITY = "community"

SHARE_SCOPE_ANYONE = "anyone_with_link"
SHARE_SCOPE_MEMBERS = "members"
SHARE_SCOPES = (SHARE_SCOPE_ANYONE, SHARE_SCOPE_MEMBERS)

TITLE_MAX = 300
CONTENT_MAX = 1_000_000

# Propriedades (metadados estilo Obsidian): lista ordenada de pares
# {"key", "value"}. Lista (e não objeto) porque o JSONB do Postgres reordena
# as chaves de um objeto e a ordem importa para quem escreveu.
PROPERTY_KEY_MAX = 40
PROPERTY_VALUE_MAX = 200
PROPERTIES_MAX = 30

# Anexos (imagens) das notas: guardados FORA da pasta de conteúdo pública do
# LearnHouse e servidos só por endpoint autenticado (ver
# services/notes/attachments.py).
ATTACHMENT_SCOPE_NOTE = "note"
ATTACHMENT_SCOPE_DISCUSSION = "discussion"

# Sincronização do Caderno offline (design §6.3): cada nota/coleção tem uma
# revisão (sobe a cada gravação) e um ``change_seq`` (posição no feed), tirado
# de um contador por pessoa (``note_sync_counter``). Exclusão definitiva vira
# lápide, guardada por TOMBSTONE_DAYS.
TOMBSTONE_DAYS = 90
SYNC_LIMIT_DEFAULT = 200
SYNC_LIMIT_MAX = 500
EDITOR_SCHEMA_DEFAULT = 1
TOMBSTONE_KIND_NOTE = "note"
TOMBSTONE_KIND_COLLECTION = "collection"


def _revision_column() -> Column:
    return Column(Integer, nullable=False, default=1, server_default="1")


def _seq_column() -> Column:
    return Column(BigInteger, nullable=False, default=0, server_default="0")


def _json_list_column() -> Column:
    return Column(JSON().with_variant(JSONB(), "postgresql"), nullable=False, default=list, server_default="[]")


class NoteCollection(SQLModel, table=True):
    __tablename__ = "note_collection"
    __table_args__ = (
        Index("ix_note_collection_user_org", "user_id", "org_id"),
        Index("ix_note_collection_user_seq", "user_id", "change_seq"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    collection_uuid: str = Field(sa_column=Column(String(64), nullable=False, unique=True, index=True))
    user_id: int = Field(sa_column=Column(Integer, ForeignKey("user.id", ondelete="CASCADE"), nullable=False))
    org_id: int = Field(sa_column=Column(Integer, ForeignKey("organization.id", ondelete="CASCADE"), nullable=False))
    name: str = Field(sa_column=Column(String(200), nullable=False))
    parent_id: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, ForeignKey("note_collection.id", ondelete="SET NULL"), nullable=True),
    )
    position: int = Field(default=0, sa_column=Column(Integer, nullable=False, default=0, server_default="0"))
    revision: int = Field(default=1, sa_column=_revision_column())
    change_seq: int = Field(default=0, sa_column=_seq_column())
    created_at: str = Field(default="", sa_column=Column(String(40), nullable=False, default=""))
    updated_at: str = Field(default="", sa_column=Column(String(40), nullable=False, default=""))


class Note(SQLModel, table=True):
    __tablename__ = "note"
    __table_args__ = (
        UniqueConstraint("user_id", "org_id", "tcd_date", name="uq_note_user_org_tcd_date"),
        Index("ix_note_user_org_deleted", "user_id", "org_id", "deleted_at"),
        Index("ix_note_user_org_updated", "user_id", "org_id", "updated_at"),
        Index("ix_note_user_org_day", "user_id", "org_id", "day"),
        Index("ix_note_user_seq", "user_id", "change_seq"),
    )

    id: Optional[int] = Field(default=None, primary_key=True)
    note_uuid: str = Field(sa_column=Column(String(64), nullable=False, unique=True, index=True))
    user_id: int = Field(sa_column=Column(Integer, ForeignKey("user.id", ondelete="CASCADE"), nullable=False))
    org_id: int = Field(sa_column=Column(Integer, ForeignKey("organization.id", ondelete="CASCADE"), nullable=False))
    title: str = Field(default="", sa_column=Column(String(TITLE_MAX), nullable=False, default=""))
    content_json: str = Field(default="", sa_column=Column(Text, nullable=False, default=""))
    content_text: str = Field(default="", sa_column=Column(Text, nullable=False, default=""))
    kind: str = Field(
        default=NOTE_KIND_NOTE,
        sa_column=Column(String(10), nullable=False, default=NOTE_KIND_NOTE, server_default=NOTE_KIND_NOTE),
    )
    tcd_date: Optional[str] = Field(default=None, sa_column=Column(String(10), nullable=True))
    # Dia local da criação e dia a que a nota pertence (página do dia, design §6.9).
    created_day: str = Field(default="", sa_column=Column(String(10), nullable=False, default="", server_default=""))
    day: str = Field(default="", sa_column=Column(String(10), nullable=False, default="", server_default=""))
    collection_id: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, ForeignKey("note_collection.id", ondelete="SET NULL"), nullable=True),
    )
    visibility: str = Field(
        default=NOTE_VISIBILITY_PRIVATE,
        sa_column=Column(
            String(12), nullable=False, default=NOTE_VISIBILITY_PRIVATE, server_default=NOTE_VISIBILITY_PRIVATE
        ),
    )
    published_discussion_id: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, ForeignKey("discussion.id", ondelete="SET NULL"), nullable=True),
    )
    legacy_discussion_id: Optional[int] = Field(default=None, sa_column=Column(Integer, nullable=True))
    properties: list = Field(default_factory=list, sa_column=_json_list_column())
    revision: int = Field(default=1, sa_column=_revision_column())
    change_seq: int = Field(default=0, sa_column=_seq_column())
    # Versão do conjunto de blocos do editor que gravou o conteúdo.
    editor_schema: int = Field(
        default=EDITOR_SCHEMA_DEFAULT,
        sa_column=Column(Integer, nullable=False, default=EDITOR_SCHEMA_DEFAULT, server_default="1"),
    )
    created_at: str = Field(default="", sa_column=Column(String(40), nullable=False, default=""))
    updated_at: str = Field(default="", sa_column=Column(String(40), nullable=False, default=""))
    deleted_at: Optional[str] = Field(default=None, sa_column=Column(String(40), nullable=True))


class NoteTombstone(SQLModel, table=True):
    """Nota ou coleção apagada de vez: o feed avisa os aparelhos (90 dias)."""

    __tablename__ = "note_tombstone"
    __table_args__ = (Index("ix_note_tombstone_user_seq", "user_id", "change_seq"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    uuid: str = Field(sa_column=Column(String(64), nullable=False))
    kind: str = Field(sa_column=Column(String(12), nullable=False))
    user_id: int = Field(sa_column=Column(Integer, ForeignKey("user.id", ondelete="CASCADE"), nullable=False))
    org_id: int = Field(sa_column=Column(Integer, ForeignKey("organization.id", ondelete="CASCADE"), nullable=False))
    change_seq: int = Field(default=0, sa_column=_seq_column())
    deleted_at: str = Field(default="", sa_column=Column(String(40), nullable=False, default=""))


class NoteSyncCounter(SQLModel, table=True):
    """Último ``change_seq`` da pessoa e até onde as lápides já foram apagadas.

    A linha é travada (UPDATE) do momento em que a transação reserva números
    até o commit: assim a ordem dos números é a ordem dos commits da pessoa, e
    o feed nunca pula uma mudança.
    """

    __tablename__ = "note_sync_counter"

    user_id: int = Field(
        sa_column=Column(Integer, ForeignKey("user.id", ondelete="CASCADE"), primary_key=True, autoincrement=False)
    )
    last_seq: int = Field(default=0, sa_column=Column(BigInteger, nullable=False, default=0, server_default="0"))
    purged_through: int = Field(default=0, sa_column=Column(BigInteger, nullable=False, default=0, server_default="0"))


class NoteTag(SQLModel, table=True):
    __tablename__ = "note_tag"
    __table_args__ = (UniqueConstraint("user_id", "org_id", "name_lower", name="uq_note_tag_user_org_name"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    tag_uuid: str = Field(sa_column=Column(String(64), nullable=False, unique=True, index=True))
    user_id: int = Field(sa_column=Column(Integer, ForeignKey("user.id", ondelete="CASCADE"), nullable=False))
    org_id: int = Field(sa_column=Column(Integer, ForeignKey("organization.id", ondelete="CASCADE"), nullable=False))
    name: str = Field(sa_column=Column(String(60), nullable=False))
    name_lower: str = Field(sa_column=Column(String(60), nullable=False))


class NoteTagMap(SQLModel, table=True):
    __tablename__ = "note_tag_map"
    __table_args__ = (PrimaryKeyConstraint("note_id", "tag_id", name="pk_note_tag_map"),)

    note_id: int = Field(sa_column=Column(Integer, ForeignKey("note.id", ondelete="CASCADE"), nullable=False))
    tag_id: int = Field(
        sa_column=Column(Integer, ForeignKey("note_tag.id", ondelete="CASCADE"), nullable=False, index=True)
    )


class NoteLink(SQLModel, table=True):
    __tablename__ = "note_link"
    __table_args__ = (Index("ix_note_link_target_title", "target_title_lower"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    source_note_id: int = Field(
        sa_column=Column(Integer, ForeignKey("note.id", ondelete="CASCADE"), nullable=False, index=True)
    )
    target_note_id: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, ForeignKey("note.id", ondelete="SET NULL"), nullable=True, index=True),
    )
    target_title: str = Field(sa_column=Column(String(TITLE_MAX), nullable=False))
    target_title_lower: str = Field(sa_column=Column(String(TITLE_MAX), nullable=False))


class NoteBibleRef(SQLModel, table=True):
    __tablename__ = "note_bible_ref"
    __table_args__ = (Index("ix_note_bible_ref_book_chapter", "book", "chapter"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    note_id: int = Field(
        sa_column=Column(Integer, ForeignKey("note.id", ondelete="CASCADE"), nullable=False, index=True)
    )
    book: str = Field(sa_column=Column(String(3), nullable=False))
    chapter: int = Field(sa_column=Column(Integer, nullable=False))
    verse_start: Optional[int] = Field(default=None, sa_column=Column(Integer, nullable=True))
    verse_end: Optional[int] = Field(default=None, sa_column=Column(Integer, nullable=True))


class NoteProperty(SQLModel, table=True):
    """Índice das propriedades de cada nota (para filtrar a lista).

    Espelho de ``note.properties``, refeito a cada salvamento, como as tags.
    """

    __tablename__ = "note_property"
    __table_args__ = (Index("ix_note_property_key_value", "key_lower", "value_lower"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    note_id: int = Field(
        sa_column=Column(Integer, ForeignKey("note.id", ondelete="CASCADE"), nullable=False, index=True)
    )
    key_lower: str = Field(sa_column=Column(String(PROPERTY_KEY_MAX), nullable=False))
    value: str = Field(default="", sa_column=Column(String(PROPERTY_VALUE_MAX), nullable=False, default=""))
    value_lower: str = Field(default="", sa_column=Column(String(PROPERTY_VALUE_MAX), nullable=False, default=""))


class NoteAttachment(SQLModel, table=True):
    """Imagem anexada a uma nota (ou cópia dela numa discussion publicada).

    - ``scope='note'``: privada ao dono (``user_id``); conta na quota.
    - ``scope='discussion'``: cópia feita ao publicar na comunidade; servida
      com a regra de leitura da discussion (``discussion_id``).
    ``storage_key`` é gerado pelo servidor (nunca vem do cliente).
    """

    __tablename__ = "note_attachment"
    __table_args__ = (Index("ix_note_attachment_user_scope", "user_id", "scope"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    attachment_uuid: str = Field(sa_column=Column(String(64), nullable=False, unique=True, index=True))
    user_id: int = Field(sa_column=Column(Integer, ForeignKey("user.id", ondelete="CASCADE"), nullable=False))
    org_id: int = Field(sa_column=Column(Integer, ForeignKey("organization.id", ondelete="CASCADE"), nullable=False))
    scope: str = Field(
        default=ATTACHMENT_SCOPE_NOTE,
        sa_column=Column(String(12), nullable=False, default=ATTACHMENT_SCOPE_NOTE,
                         server_default=ATTACHMENT_SCOPE_NOTE),
    )
    note_id: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, ForeignKey("note.id", ondelete="SET NULL"), nullable=True, index=True),
    )
    discussion_id: Optional[int] = Field(
        default=None,
        sa_column=Column(Integer, ForeignKey("discussion.id", ondelete="SET NULL"), nullable=True, index=True),
    )
    storage_key: str = Field(sa_column=Column(String(200), nullable=False))
    mime: str = Field(sa_column=Column(String(40), nullable=False))
    size: int = Field(default=0, sa_column=Column(Integer, nullable=False, default=0))
    width: Optional[int] = Field(default=None, sa_column=Column(Integer, nullable=True))
    height: Optional[int] = Field(default=None, sa_column=Column(Integer, nullable=True))
    created_at: str = Field(default="", sa_column=Column(String(40), nullable=False, default=""))


class NoteShare(SQLModel, table=True):
    __tablename__ = "note_share"

    id: Optional[int] = Field(default=None, primary_key=True)
    share_uuid: str = Field(sa_column=Column(String(64), nullable=False, unique=True, index=True))
    note_id: int = Field(
        sa_column=Column(Integer, ForeignKey("note.id", ondelete="CASCADE"), nullable=False, index=True)
    )
    token_hash: str = Field(sa_column=Column(String(64), nullable=False, unique=True, index=True))
    scope: str = Field(sa_column=Column(String(20), nullable=False))
    created_by: int = Field(sa_column=Column(Integer, ForeignKey("user.id", ondelete="CASCADE"), nullable=False))
    created_at: str = Field(default="", sa_column=Column(String(40), nullable=False, default=""))
    expires_at: Optional[str] = Field(default=None, sa_column=Column(String(40), nullable=True))
    revoked_at: Optional[str] = Field(default=None, sa_column=Column(String(40), nullable=True))


TEMPLATE_NAME_MAX = 120
TEMPLATES_PER_USER_ORG = 100


class NoteTemplate(SQLModel, table=True):
    """Modelo de nota salvo pela pessoa (privado ao dono, como as notas)."""

    __tablename__ = "note_template"
    __table_args__ = (Index("ix_note_template_user_org", "user_id", "org_id"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    template_uuid: str = Field(sa_column=Column(String(64), nullable=False, unique=True, index=True))
    user_id: int = Field(sa_column=Column(Integer, ForeignKey("user.id", ondelete="CASCADE"), nullable=False))
    org_id: int = Field(sa_column=Column(Integer, ForeignKey("organization.id", ondelete="CASCADE"), nullable=False))
    name: str = Field(sa_column=Column(String(TEMPLATE_NAME_MAX), nullable=False))
    content_json: str = Field(default="", sa_column=Column(Text, nullable=False, default=""))
    kind: Optional[str] = Field(default=None, sa_column=Column(String(10), nullable=True))
    properties: list = Field(default_factory=list, sa_column=_json_list_column())
    created_at: str = Field(default="", sa_column=Column(String(40), nullable=False, default=""))
    updated_at: str = Field(default="", sa_column=Column(String(40), nullable=False, default=""))


# ---------------------------------------------------------------------------
# Esquemas de entrada/saída
# ---------------------------------------------------------------------------


class BibleRefIn(BaseModel):
    book: str
    chapter: int
    verse_start: Optional[int] = None
    verse_end: Optional[int] = None


class BibleRefOut(BaseModel):
    book: str
    chapter: int
    verse_start: Optional[int] = None
    verse_end: Optional[int] = None


class PropertyItem(BaseModel):
    key: str
    value: str = ""


class PropertyValueCount(BaseModel):
    value: str
    count: int = 0


class PropertyKeyValues(BaseModel):
    key: str
    values: List[PropertyValueCount] = []


class AttachmentRead(BaseModel):
    attachment_uuid: str
    mime: str
    size: int
    width: Optional[int] = None
    height: Optional[int] = None


class AttachmentUsage(BaseModel):
    used: int
    quota: int
    max_file: int


class NoteLinkOut(BaseModel):
    target_title: str
    target_note_uuid: Optional[str] = None


class NoteSummary(BaseModel):
    note_uuid: str
    title: str
    kind: str
    tcd_date: Optional[str] = None
    collection_uuid: Optional[str] = None
    visibility: str
    excerpt: str = ""
    tags: List[str] = []
    properties: List[PropertyItem] = []
    day: Optional[str] = None
    created_at: str
    updated_at: str
    deleted_at: Optional[str] = None


class NoteRead(BaseModel):
    note_uuid: str
    org_id: int
    title: str
    content_json: str
    kind: str
    tcd_date: Optional[str] = None
    collection_uuid: Optional[str] = None
    visibility: str
    tags: List[str] = []
    properties: List[PropertyItem] = []
    links: List[NoteLinkOut] = []
    bible_refs: List[BibleRefOut] = []
    published_discussion_uuid: Optional[str] = None
    published_community_uuid: Optional[str] = None
    day: Optional[str] = None
    created_at: str
    updated_at: str
    deleted_at: Optional[str] = None
    revision: int = 1
    editor_schema: int = 1


class NoteListResponse(BaseModel):
    items: List[NoteSummary]
    total: int
    page: int
    limit: int


class NoteCreate(BaseModel):
    org_id: int
    local_date: Optional[str] = None
    title: str = ""
    content_json: str = ""
    kind: str = NOTE_KIND_NOTE
    collection_uuid: Optional[str] = None
    bible_refs: Optional[List[BibleRefIn]] = None
    properties: Optional[List[PropertyItem]] = None
    # Sincronização offline: uuid gerado no aparelho (criação idempotente) e
    # versão do formato do editor que gravou o conteúdo.
    note_uuid: Optional[str] = None
    editor_schema: Optional[int] = None


class NoteUpdate(BaseModel):
    title: Optional[str] = None
    content_json: Optional[str] = None
    collection_uuid: Optional[str] = None
    bible_refs: Optional[List[BibleRefIn]] = None
    properties: Optional[List[PropertyItem]] = None
    # Revisão que o aparelho editou: se a do servidor mudou, 409.
    base_revision: Optional[int] = None
    editor_schema: Optional[int] = None


class TcdRequest(BaseModel):
    org_id: int
    date: str
    note_uuid: Optional[str] = None


class TcdCalendar(BaseModel):
    dates: List[str]
    streak: int
    # Dias do mês com outras notas (não Tempo com Deus), fora da lixeira.
    note_dates: List[str] = []


class DayNotes(BaseModel):
    date: str
    tcd: Optional[NoteSummary] = None
    notes: List[NoteSummary] = []


class CollectionRead(BaseModel):
    collection_uuid: str
    name: str
    parent_uuid: Optional[str] = None
    position: int = 0
    note_count: int = 0
    revision: int = 1


class CollectionCreate(BaseModel):
    org_id: int
    name: str
    parent_uuid: Optional[str] = None
    collection_uuid: Optional[str] = None


class CollectionUpdate(BaseModel):
    name: Optional[str] = None
    parent_uuid: Optional[str] = None
    position: Optional[int] = None


# --- Feed /notes/sync (sincronização offline) -------------------------------


class NoteSyncItem(BaseModel):
    note_uuid: str
    org_id: int
    title: str
    content_json: str
    kind: str
    tcd_date: Optional[str] = None
    collection_uuid: Optional[str] = None
    visibility: str
    properties: List[PropertyItem] = []
    tags: List[str] = []
    day: Optional[str] = None
    created_day: Optional[str] = None
    revision: int
    editor_schema: int
    change_seq: int
    created_at: str
    updated_at: str
    deleted_at: Optional[str] = None


class CollectionSyncItem(BaseModel):
    collection_uuid: str
    name: str
    parent_uuid: Optional[str] = None
    position: int = 0
    revision: int
    change_seq: int
    created_at: str
    updated_at: str


class TombstoneItem(BaseModel):
    uuid: str
    kind: str
    change_seq: int
    deleted_at: str


class SyncResponse(BaseModel):
    notes: List[NoteSyncItem] = []
    collections: List[CollectionSyncItem] = []
    tombstones: List[TombstoneItem] = []
    cursor: int
    has_more: bool
    full_resync: bool = False


class TagRead(BaseModel):
    tag_uuid: str
    name: str
    count: int = 0


class TagRename(BaseModel):
    name: str


class ShareCreate(BaseModel):
    scope: str = SHARE_SCOPE_ANYONE
    expires_in_days: Optional[int] = None


class ShareRead(BaseModel):
    share_uuid: str
    scope: str
    created_at: str
    expires_at: Optional[str] = None


class ShareCreated(ShareRead):
    token: str


class SharedNoteRead(BaseModel):
    title: str
    content_json: str
    kind: str
    tcd_date: Optional[str] = None
    updated_at: str
    author_name: str = ""
    scope: str
    properties: List[PropertyItem] = []


class PublishRequest(BaseModel):
    community_uuid: str
    label: Optional[str] = None


class PublishResult(BaseModel):
    discussion_uuid: str
    community_uuid: str


class MigrateLegacyResult(BaseModel):
    copied: int


class TemplateRead(BaseModel):
    template_uuid: str
    name: str
    kind: Optional[str] = None
    content_json: str
    properties: List[PropertyItem] = []
    created_at: str
    updated_at: str


class TemplateCreate(BaseModel):
    org_id: int
    name: str
    content_json: str = ""
    kind: Optional[str] = None
    properties: Optional[List[PropertyItem]] = None


class TemplateUpdate(BaseModel):
    name: Optional[str] = None
    content_json: Optional[str] = None
    kind: Optional[str] = None
    properties: Optional[List[PropertyItem]] = None
