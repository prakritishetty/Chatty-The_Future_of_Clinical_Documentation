import uuid
from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

import config
import dental
import jobs
import storage
from common import as_uuid, get_or_404, parse_teeth, read_upload, ser_document, store_document
from database import get_db
from models import Document, ImportJob, Patient, User
from routers.clinical import VisitBody, create_visit
from routers.patients import PatientBody, new_patient
from security import require_staff

router = APIRouter(prefix="/api/imports", tags=["handwritten imports"])


def ser_job(job: ImportJob, doc: Document | None) -> dict:
    return {
        "id": str(job.id),
        "status": job.status,
        "result": job.result or {},
        "candidates": job.candidates or [],
        "patient_id": str(job.patient_id) if job.patient_id else None,
        "error": job.error,
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "document": ser_document(doc) if doc else None,
    }


@router.post("")
async def upload_pages(
    files: list[UploadFile] = File(...),
    patient_id: str | None = Form(None),
    user: User = Depends(require_staff),
    db: AsyncSession = Depends(get_db),
):
    if len(files) > 60:
        raise HTTPException(400, "Upload at most 60 pages at a time")
    pid = as_uuid(patient_id, "patient") if patient_id else None
    if pid and not await db.get(Patient, pid):
        raise HTTPException(404, "Unknown patient")
    created = []
    for f in files:
        data = await read_upload(f, config.MAX_UPLOAD_MB)
        mime = storage.sniff_mime(data, f.content_type, f.filename)
        if mime not in ("image/jpeg", "image/png", "image/webp"):
            raise HTTPException(415, f"{f.filename}: upload photos of the pages (JPG, PNG or WebP)")
        doc = store_document(db, data, mime, kind="handwritten", patient_id=pid, user=user,
                             title=f.filename or "Case sheet", filename=f.filename)
        await db.flush()
        job = ImportJob(document_id=doc.id, patient_id=pid, created_by=user.id)
        db.add(job)
        created.append((job, doc))
    await db.commit()
    jobs.kick_imports()
    return [ser_job(j, d) for j, d in created]


@router.get("")
async def list_jobs(status: str | None = None, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    stmt = select(ImportJob, Document).join(Document, Document.id == ImportJob.document_id)
    if status:
        stmt = stmt.where(ImportJob.status.in_(status.split(",")))
    rows = (await db.execute(stmt.order_by(ImportJob.created_at).limit(200))).all()
    counts = dict((await db.execute(select(ImportJob.status, func.count()).group_by(ImportJob.status))).all())
    return {"items": [ser_job(j, d) for j, d in rows], "counts": counts}


class Entry(BaseModel):
    entry_date: date | None = Field(default=None, alias="date")
    text: str = Field(min_length=1, max_length=8000)
    teeth: list[int] = []
    amount: int | None = Field(default=None, ge=0, le=10_000_000)


class ApproveImport(BaseModel):
    patient_id: uuid.UUID | None = None
    new_patient: PatientBody | None = None
    entries: list[Entry] = Field(min_length=1)


@router.post("/{job_id}/approve")
async def approve(job_id: str, body: ApproveImport, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    job = await get_or_404(db, ImportJob, job_id, "import")
    if job.status == "done":
        raise HTTPException(409, "Already imported")
    doc = await db.get(Document, job.document_id)
    if body.patient_id:
        patient = await get_or_404(db, Patient, body.patient_id, "patient")
    elif body.new_patient:
        patient = new_patient(body.new_patient)
        db.add(patient)
        await db.flush()
    else:
        raise HTTPException(400, "Choose the patient this page belongs to")
    visits = []
    for e in body.entries:
        note, done, planned = dental.structure_note(e.text)
        visit_body = VisitBody(
            patient_id=patient.id,
            visit_date=e.entry_date or (doc.created_at.date() if doc.created_at else config.clinic_today()),
            transcript=e.text,
            note=note,
            teeth=parse_teeth(e.teeth) or dental.extract_teeth(e.text),
            procedures=done,
            planned_procedures=planned,
            alerts=dental.extract_alerts(e.text),
            medications=dental.extract_medications(e.text),
            billing=[{"label": "Treatment (from old records)", "amount": e.amount, "status": "collected"}] if e.amount else [],
        )
        result = await create_visit(db, visit_body, user, "handwritten", document_id=doc.id, summarize=False)
        visits.append(result["visit"])
    doc.patient_id = patient.id
    job.patient_id = patient.id
    job.status = "done"
    await db.commit()
    return {"patient_id": str(patient.id), "visits": visits}


@router.post("/{job_id}/skip")
async def skip(job_id: str, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    job = await get_or_404(db, ImportJob, job_id, "import")
    job.status = "skipped"
    await db.commit()
    return {"ok": True}


@router.post("/{job_id}/retry")
async def retry(job_id: str, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    job = await get_or_404(db, ImportJob, job_id, "import")
    job.status = "queued"
    job.error = None
    await db.commit()
    jobs.kick_imports()
    return {"ok": True}
