from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

import config
import storage
from common import (
    DOCUMENT_KINDS,
    as_uuid,
    get_or_404,
    parse_teeth,
    read_upload,
    ser_document,
    store_document,
)
from database import get_db
from models import Document, Patient, User
from security import STAFF_ROLES, current_user, require_staff

router = APIRouter(prefix="/api/documents", tags=["documents"])

UPLOAD_KINDS = {"radiograph", "report", "photo", "handwritten", "prescription", "scan_model", "other"}
ACCEPTED = {"image/jpeg", "image/png", "image/webp", "image/heic", "application/pdf", "application/dicom",
            "application/ply", "model/stl"}


def _can_read(user: User, doc: Document) -> bool:
    if user.role in STAFF_ROLES:
        return True
    return (
        user.role == "patient"
        and doc.patient_id is not None
        and doc.patient_id == user.patient_id
        and (doc.visible_to_patient or doc.uploaded_via == "patient")
        and doc.kind != "audio"
    )


def _safe_name(doc: Document) -> str:
    base = (doc.filename or doc.title or "file").replace('"', "").replace("\\", "").replace("/", "")
    return "".join(ch for ch in base if ch.isprintable())[:80] or "file"


@router.post("")
async def upload(
    file: UploadFile = File(...),
    patient_id: str | None = Form(None),
    kind: str = Form("other"),
    subtype: str | None = Form(None),
    title: str = Form(""),
    teeth: str | None = Form(None),
    taken_on: date | None = Form(None),
    visible_to_patient: bool = Form(False),
    notes: str | None = Form(None),
    user: User = Depends(require_staff),
    db: AsyncSession = Depends(get_db),
):
    if kind not in UPLOAD_KINDS:
        raise HTTPException(400, "Unknown document type")
    pid = as_uuid(patient_id, "patient") if patient_id else None
    if pid and not await db.get(Patient, pid):
        raise HTTPException(404, "Unknown patient")
    data = await read_upload(file, config.MAX_UPLOAD_MB)
    mime = storage.sniff_mime(data, file.content_type, file.filename)
    if mime not in ACCEPTED:
        raise HTTPException(415, "Upload a photo (JPG/PNG/WebP/HEIC), PDF, DICOM, PLY or STL file")
    doc = store_document(
        db, data, mime, kind=kind, patient_id=pid, user=user, title=title or (file.filename or kind),
        filename=file.filename, subtype=subtype, teeth=parse_teeth(teeth), taken_on=taken_on,
        visible_to_patient=visible_to_patient, notes=notes,
    )
    await db.commit()
    return ser_document(doc)


@router.get("/{doc_id}")
async def meta(doc_id: str, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    doc = await get_or_404(db, Document, doc_id, "document")
    if not _can_read(user, doc):
        raise HTTPException(404, "Unknown document")
    return ser_document(doc)


@router.get("/{doc_id}/file")
async def file(doc_id: str, download: bool = False, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    doc = await get_or_404(db, Document, doc_id, "document")
    if not _can_read(user, doc):
        raise HTTPException(404, "Unknown document")
    disposition = "attachment" if download else "inline"
    return Response(
        storage.get(doc.blob_key),
        media_type=doc.mime,
        headers={
            "Content-Disposition": f'{disposition}; filename="{_safe_name(doc)}"',
            "Cache-Control": "private, max-age=3600",
        },
    )


@router.get("/{doc_id}/thumb")
async def thumb(doc_id: str, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    doc = await get_or_404(db, Document, doc_id, "document")
    if not _can_read(user, doc) or not doc.thumb_key:
        raise HTTPException(404, "No preview")
    return Response(storage.get(doc.thumb_key), media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


class DocPatch(BaseModel):
    patient_id: str | None = None
    kind: str | None = None
    subtype: str | None = Field(default=None, max_length=40)
    title: str | None = Field(default=None, max_length=200)
    teeth: list[int] | None = None
    taken_on: date | None = None
    visible_to_patient: bool | None = None
    notes: str | None = Field(default=None, max_length=2000)


@router.patch("/{doc_id}")
async def edit(doc_id: str, body: DocPatch, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    doc = await get_or_404(db, Document, doc_id, "document")
    data = body.model_dump(exclude_unset=True)
    if "patient_id" in data:
        pid = as_uuid(data.pop("patient_id"), "patient")
        if not await db.get(Patient, pid):
            raise HTTPException(404, "Unknown patient")
        doc.patient_id = pid
    if "kind" in data:
        kind = data.pop("kind")
        if kind not in DOCUMENT_KINDS:
            raise HTTPException(400, "Unknown document type")
        doc.kind = kind
    if "teeth" in data:
        doc.teeth = parse_teeth(data.pop("teeth"))
    for key, value in data.items():
        setattr(doc, key, value)
    await db.commit()
    return ser_document(doc)


@router.delete("/{doc_id}")
async def remove(doc_id: str, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    doc = await get_or_404(db, Document, doc_id, "document")
    storage.remove(doc.blob_key)
    storage.remove(doc.thumb_key)
    await db.delete(doc)
    await db.commit()
    return {"ok": True}
