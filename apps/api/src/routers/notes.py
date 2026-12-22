"""Caderno Bíblico — /api/v1/notes.

Tudo aqui é da própria pessoa logada (sessão; tokens de API e visitantes
recusados). As rotas abertas são ``GET /shared/{token}`` (e as imagens dessa
nota), que leem uma nota compartilhada por link com token válido, e a imagem
copiada para uma discussion publicada, que segue a regra de leitura dela.
"""

from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, Response, UploadFile
from sqlmodel.ext.asyncio.session import AsyncSession

from src.core.events.database import get_db_session
from src.db.notes import (
    AttachmentRead,
    AttachmentUsage,
    CollectionCreate,
    CollectionRead,
    CollectionUpdate,
    MigrateLegacyResult,
    NoteCreate,
    NoteListResponse,
    NoteRead,
    NoteSummary,
    NoteUpdate,
    PropertyKeyValues,
    PublishRequest,
    PublishResult,
    ShareCreate,
    ShareCreated,
    ShareRead,
    SharedNoteRead,
    TagRead,
    TagRename,
    TcdCalendar,
    DayNotes,
    TcdRequest,
    TemplateCreate,
    TemplateRead,
    TemplateUpdate,
    SYNC_LIMIT_DEFAULT,
    SYNC_LIMIT_MAX,
    SyncResponse,
)
from src.security.auth import get_current_user
from src.services.notes import attachments as att_svc
from src.services.notes import feed as feed_svc
from src.services.notes import notes as svc
from src.services.notes import templates as tpl_svc

router = APIRouter()


# --- rotas fixas (antes de /{note_uuid}) -----------------------------------


@router.get("", response_model=NoteListResponse, summary="List my notes")
async def api_list_notes(
    org_id: int = Query(...),
    collection_uuid: Optional[str] = Query(default=None),
    tag: Optional[str] = Query(default=None),
    kind: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None, max_length=200),
    date_from: Optional[str] = Query(default=None),
    date_to: Optional[str] = Query(default=None),
    trash: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=50, ge=1, le=100),
    prop: Optional[List[str]] = Query(default=None, description="Filtro por propriedade: chave:valor (repetível)"),
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    return await svc.list_notes(db, current_user, org_id, collection_uuid, tag, kind, q,
                                date_from, date_to, trash, page, limit, prop)


@router.post("", response_model=NoteRead, summary="Create a note")
async def api_create_note(body: NoteCreate, current_user=Depends(get_current_user),
                          db: AsyncSession = Depends(get_db_session)):
    return await svc.create_note(db, current_user, body)


@router.get("/resolve", response_model=NoteSummary, summary="Find my note by exact title")
async def api_resolve(org_id: int = Query(...), title: str = Query(..., max_length=300),
                      current_user=Depends(get_current_user), db: AsyncSession = Depends(get_db_session)):
    return await svc.resolve_title(db, current_user, org_id, title)


# Antes de GET /{note_uuid}: senão "sync" seria lido como uuid de nota.
@router.get("/sync", response_model=SyncResponse, summary="Changes since a cursor (offline sync)")
async def api_sync(org_id: int = Query(...), since: int = Query(0, ge=0),
                   limit: int = Query(SYNC_LIMIT_DEFAULT, ge=1, le=SYNC_LIMIT_MAX),
                   current_user=Depends(get_current_user), db: AsyncSession = Depends(get_db_session)):
    return await feed_svc.sync_feed(db, current_user, org_id, since, limit)


@router.post("/tcd", response_model=NoteRead, summary="Get or create the TCD of a day")
async def api_tcd(body: TcdRequest, current_user=Depends(get_current_user),
                  db: AsyncSession = Depends(get_db_session)):
    return await svc.get_or_create_tcd(db, current_user, body.org_id, body.date, note_uuid=body.note_uuid)


@router.get("/tcd-calendar", response_model=TcdCalendar, summary="TCD days of a month and streak")
async def api_tcd_calendar(org_id: int = Query(...), month: str = Query(...), today: Optional[str] = Query(default=None),
                           current_user=Depends(get_current_user), db: AsyncSession = Depends(get_db_session)):
    return await svc.tcd_calendar(db, current_user, org_id, month, today)


@router.get("/day/{date}", response_model=DayNotes, summary="All my notes of a day (TCD first)")
async def api_day(date: str, org_id: int = Query(...), current_user=Depends(get_current_user),
                  db: AsyncSession = Depends(get_db_session)):
    return await svc.notes_of_day(db, current_user, org_id, date)


@router.get("/tcd/{date}", response_model=NoteRead, summary="Get the TCD of a day")
async def api_get_tcd(date: str, org_id: int = Query(...), current_user=Depends(get_current_user),
                      db: AsyncSession = Depends(get_db_session)):
    return await svc.get_tcd(db, current_user, org_id, date)


@router.get("/templates", response_model=List[TemplateRead], summary="List my note templates")
async def api_list_templates(org_id: int = Query(...), current_user=Depends(get_current_user),
                             db: AsyncSession = Depends(get_db_session)):
    return await tpl_svc.list_templates(db, current_user, org_id)


@router.post("/templates", response_model=TemplateRead, summary="Save a note template")
async def api_create_template(body: TemplateCreate, current_user=Depends(get_current_user),
                              db: AsyncSession = Depends(get_db_session)):
    return await tpl_svc.create_template(db, current_user, body)


@router.put("/templates/{template_uuid}", response_model=TemplateRead, summary="Update my note template")
async def api_update_template(template_uuid: str, body: TemplateUpdate, current_user=Depends(get_current_user),
                              db: AsyncSession = Depends(get_db_session)):
    return await tpl_svc.update_template(db, current_user, template_uuid, body)


@router.delete("/templates/{template_uuid}", summary="Delete my note template")
async def api_delete_template(template_uuid: str, current_user=Depends(get_current_user),
                              db: AsyncSession = Depends(get_db_session)):
    return await tpl_svc.delete_template(db, current_user, template_uuid)


@router.get("/collections", response_model=List[CollectionRead], summary="List my collections")
async def api_list_collections(org_id: int = Query(...), current_user=Depends(get_current_user),
                               db: AsyncSession = Depends(get_db_session)):
    return await svc.list_collections(db, current_user, org_id)


@router.post("/collections", response_model=CollectionRead, summary="Create a collection")
async def api_create_collection(body: CollectionCreate, current_user=Depends(get_current_user),
                                db: AsyncSession = Depends(get_db_session)):
    return await svc.create_collection(db, current_user, body)


@router.put("/collections/{collection_uuid}", response_model=CollectionRead, summary="Rename/move a collection")
async def api_update_collection(collection_uuid: str, body: CollectionUpdate, current_user=Depends(get_current_user),
                                db: AsyncSession = Depends(get_db_session)):
    return await svc.update_collection(db, current_user, collection_uuid, body)


@router.delete("/collections/{collection_uuid}", summary="Delete a collection (notes are kept)")
async def api_delete_collection(collection_uuid: str, current_user=Depends(get_current_user),
                                db: AsyncSession = Depends(get_db_session)):
    return await svc.delete_collection(db, current_user, collection_uuid)


@router.get("/properties", response_model=List[PropertyKeyValues], summary="Property keys and values in use")
async def api_list_properties(org_id: int = Query(...), current_user=Depends(get_current_user),
                              db: AsyncSession = Depends(get_db_session)):
    return await svc.list_property_values(db, current_user, org_id)


@router.get("/attachments/usage", response_model=AttachmentUsage, summary="My image storage usage")
async def api_attachment_usage(current_user=Depends(get_current_user), db: AsyncSession = Depends(get_db_session)):
    user_id = await svc.require_user_id(current_user)
    return await att_svc.usage(db, user_id)


@router.get("/attachments/{attachment_uuid}", summary="Image of my note (owner only)")
async def api_get_attachment(attachment_uuid: str, current_user=Depends(get_current_user),
                             db: AsyncSession = Depends(get_db_session)):
    user_id = await svc.require_user_id(current_user)
    att = await att_svc.owned_attachment(db, user_id, attachment_uuid)
    data = await att_svc.load_bytes(att.storage_key)
    return Response(content=data, headers=att_svc.image_headers(att, cache="private, max-age=3600"))


@router.get("/discussion-attachments/{attachment_uuid}", summary="Image of a note published in a community")
async def api_get_discussion_attachment(attachment_uuid: str, request: Request,
                                        current_user=Depends(get_current_user),
                                        db: AsyncSession = Depends(get_db_session)):
    from src.db.users import AnonymousUser

    att = await att_svc.discussion_attachment(request, db, current_user, attachment_uuid)
    data = await att_svc.load_bytes(att.storage_key)
    if isinstance(current_user, AnonymousUser):
        # N59: visitante só chega aqui pela leitura completa do /p/. Nada de
        # cópia guardada (o autor pode desligar a qualquer hora) nem índice.
        headers = att_svc.image_headers(att, cache="no-store")
        headers["X-Robots-Tag"] = "noindex"
        return Response(content=data, headers=headers)
    return Response(content=data, headers=att_svc.image_headers(att, cache="private, max-age=300"))


@router.get("/tags", response_model=List[TagRead], summary="List my tags")
async def api_list_tags(org_id: int = Query(...), current_user=Depends(get_current_user),
                        db: AsyncSession = Depends(get_db_session)):
    return await svc.list_tags(db, current_user, org_id)


@router.put("/tags/{tag_uuid}", response_model=TagRead, summary="Rename (or merge) a tag")
async def api_rename_tag(tag_uuid: str, body: TagRename, current_user=Depends(get_current_user),
                         db: AsyncSession = Depends(get_db_session)):
    return await svc.rename_tag(db, current_user, tag_uuid, body.name)


@router.post("/migrate-legacy", response_model=MigrateLegacyResult,
             summary="Copy my old private discussions into the notebook")
async def api_migrate_legacy(org_id: int = Query(...), current_user=Depends(get_current_user),
                             db: AsyncSession = Depends(get_db_session)):
    return MigrateLegacyResult(copied=await svc.migrate_legacy(db, current_user, org_id))


@router.get("/shared/{token}", response_model=SharedNoteRead, summary="Read a note shared by link")
async def api_read_shared(token: str, response: Response, current_user=Depends(get_current_user),
                          db: AsyncSession = Depends(get_db_session)):
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    response.headers["Referrer-Policy"] = "no-referrer"
    return await svc.read_shared(db, current_user, token)


@router.get("/shared/{token}/attachments/{attachment_uuid}", summary="Image of a note shared by link")
async def api_shared_attachment(token: str, attachment_uuid: str, current_user=Depends(get_current_user),
                                db: AsyncSession = Depends(get_db_session)):
    _share, note = await svc.resolve_share(db, current_user, token)
    att = await att_svc.shared_attachment(db, note, attachment_uuid)
    data = await att_svc.load_bytes(att.storage_key)
    headers = att_svc.image_headers(att, cache="no-store")
    headers["X-Robots-Tag"] = "noindex, nofollow"
    return Response(content=data, headers=headers)


# --- nota ------------------------------------------------------------------


@router.get("/{note_uuid}", response_model=NoteRead, summary="Get my note")
async def api_get_note(note_uuid: str, current_user=Depends(get_current_user),
                       db: AsyncSession = Depends(get_db_session)):
    return await svc.get_note(db, current_user, note_uuid)


@router.put("/{note_uuid}", response_model=NoteRead, summary="Update my note (parse-on-save)")
async def api_update_note(note_uuid: str, body: NoteUpdate, current_user=Depends(get_current_user),
                          db: AsyncSession = Depends(get_db_session)):
    return await svc.update_note(db, current_user, note_uuid, body)


@router.delete("/{note_uuid}", summary="Move my note to the trash")
async def api_trash_note(note_uuid: str, base_revision: Optional[int] = Query(None),
                         current_user=Depends(get_current_user),
                         db: AsyncSession = Depends(get_db_session)):
    return await svc.trash_note(db, current_user, note_uuid, base_revision=base_revision)


@router.post("/{note_uuid}/restore", response_model=NoteRead, summary="Restore from the trash (30 days)")
async def api_restore_note(note_uuid: str, current_user=Depends(get_current_user),
                           db: AsyncSession = Depends(get_db_session)):
    return await svc.restore_note(db, current_user, note_uuid)


@router.delete("/{note_uuid}/permanent", summary="Delete a trashed note forever")
async def api_delete_permanent(note_uuid: str, base_revision: Optional[int] = Query(None),
                               current_user=Depends(get_current_user),
                               db: AsyncSession = Depends(get_db_session)):
    return await svc.delete_note_permanently(db, current_user, note_uuid, base_revision=base_revision)


@router.get("/{note_uuid}/backlinks", response_model=List[NoteSummary], summary="Notes linking here")
async def api_backlinks(note_uuid: str, current_user=Depends(get_current_user),
                        db: AsyncSession = Depends(get_db_session)):
    return await svc.backlinks(db, current_user, note_uuid)


@router.get("/{note_uuid}/export", summary="Export my note as Markdown")
async def api_export(note_uuid: str, current_user=Depends(get_current_user),
                     db: AsyncSession = Depends(get_db_session)):
    content, filename = await svc.export_markdown(db, current_user, note_uuid)
    return Response(
        content=content,
        media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.post("/{note_uuid}/attachments", response_model=AttachmentRead, summary="Upload an image to my note")
async def api_upload_attachment(note_uuid: str, file: UploadFile = File(...),
                                current_user=Depends(get_current_user),
                                db: AsyncSession = Depends(get_db_session)):
    user_id = await svc.require_user_id(current_user)
    note = await svc.get_owned_note(db, note_uuid, user_id)
    if note.deleted_at:
        raise HTTPException(status_code=404, detail="Note not found")
    await svc.require_member(db, user_id, note.org_id)
    return await att_svc.upload(db, user_id, note, file)


@router.get("/{note_uuid}/shares", response_model=List[ShareRead], summary="Active share links")
async def api_list_shares(note_uuid: str, current_user=Depends(get_current_user),
                          db: AsyncSession = Depends(get_db_session)):
    return await svc.list_shares(db, current_user, note_uuid)


@router.post("/{note_uuid}/shares", response_model=ShareCreated, summary="Create a private share link")
async def api_create_share(note_uuid: str, body: ShareCreate, response: Response,
                           current_user=Depends(get_current_user), db: AsyncSession = Depends(get_db_session)):
    response.headers["Cache-Control"] = "no-store"
    return await svc.create_share(db, current_user, note_uuid, body)


@router.delete("/{note_uuid}/shares/{share_uuid}", summary="Revoke a share link")
async def api_revoke_share(note_uuid: str, share_uuid: str, current_user=Depends(get_current_user),
                           db: AsyncSession = Depends(get_db_session)):
    return await svc.revoke_share(db, current_user, note_uuid, share_uuid)


@router.post("/{note_uuid}/publish", response_model=PublishResult, summary="Publish a copy in a community")
async def api_publish(note_uuid: str, body: PublishRequest, request: Request,
                      current_user=Depends(get_current_user), db: AsyncSession = Depends(get_db_session)):
    return await svc.publish_note(request, db, current_user, note_uuid, body)
