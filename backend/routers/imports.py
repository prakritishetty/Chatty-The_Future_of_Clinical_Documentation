"""Old diary pages: photograph them in order, check what was read, and file each entry into the right patient's history."""
import asyncio
import copy
import re
import uuid
from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

import config
import dental
import diary
import jobs
import storage
from common import get_or_404, merge_alerts, parse_teeth, patient_refs, read_upload, ser_document, ser_visit, store_document, visit_text
from database import get_db
from embeddings import embed
from matching import confident_pick, find_candidates, norm_name
from models import Document, ImportJob, Patient, User, Visit
from routers.patients import PatientBody, new_patient
from security import normalize_phone, require_staff

router = APIRouter(prefix="/api/imports", tags=["old diary pages"])

_BATCH = re.compile(r"[0-9a-f]{32}")


def _place(job: ImportJob) -> tuple[str, int]:
    result = job.result or {}
    return str(result.get("batch") or job.id.hex), int(result.get("page_no") or 0)


async def _resolved(db: AsyncSession, wanted: list[ImportJob]) -> dict[uuid.UUID, dict]:
    """A date at the top of one page carries onto the next, so pages are resolved with the earlier pages of their batch."""
    if not wanted:
        return {}
    batches = {_place(j)[0] for j in wanted}
    same = (await db.execute(select(ImportJob).where(ImportJob.result["batch"].astext.in_(batches)))).scalars().all()
    groups: dict[str, list[ImportJob]] = {}
    for job in {j.id: j for j in [*same, *wanted]}.values():
        groups.setdefault(_place(job)[0], []).append(job)
    today = config.clinic_today()
    out = {}
    for pages in groups.values():
        pages.sort(key=lambda j: (_place(j)[1], j.id.hex))
        results = [copy.deepcopy(j.result or {}) for j in pages]
        diary.resolve_pages(results, today)
        out.update({j.id: r for j, r in zip(pages, results)})
    return out


def ser_job(job: ImportJob, doc: Document | None, result: dict | None = None) -> dict:
    if result is None:
        result = job.result or {}
    entries = result.get("entries") or []
    return {
        "id": str(job.id),
        "status": job.status,
        "page_no": _place(job)[1],
        "page_date": result.get("page_date", ""),
        "first_date": next((e.get("date") for e in entries if e.get("date")), ""),
        "entries_count": len(entries),
        "manual": bool(result.get("manual")),
        "error": job.error,
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "document": ser_document(doc) if doc else None,
    }


@router.post("")
async def upload_pages(
    files: list[UploadFile] = File(...),
    batch: str | None = Form(None),
    offset: int = Form(0, ge=0, le=100_000),
    user: User = Depends(require_staff),
    db: AsyncSession = Depends(get_db),
):
    if len(files) > 60:
        raise HTTPException(400, "Upload at most 60 pages at a time")
    batch = batch if batch and _BATCH.fullmatch(batch) else uuid.uuid4().hex
    created = []
    for i, f in enumerate(files):
        data = await read_upload(f, config.MAX_UPLOAD_MB)
        mime = storage.sniff_mime(data, f.content_type, f.filename)
        if mime not in ("image/jpeg", "image/png", "image/webp"):
            raise HTTPException(415, f"{f.filename}: upload photos of the pages (JPG, PNG or WebP)")
        doc = store_document(db, data, mime, kind="diary", patient_id=None, user=user,
                             title=f"Diary page {offset + i + 1}", filename=f.filename)
        await db.flush()
        job = ImportJob(document_id=doc.id, created_by=user.id, result={"batch": batch, "page_no": offset + i})
        db.add(job)
        created.append((job, doc))
    await db.commit()
    jobs.kick_imports()
    return {"batch": batch, "pages": [ser_job(j, d) for j, d in created]}


@router.get("")
async def list_pages(status: str | None = None, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    stmt = select(ImportJob, Document).join(Document, Document.id == ImportJob.document_id)
    if status:
        stmt = stmt.where(ImportJob.status.in_(status.split(",")))
    rows = list((await db.execute(stmt.order_by(ImportJob.created_at).limit(300))).all())
    rows.sort(key=lambda r: (r[0].created_at, _place(r[0])))
    resolved = await _resolved(db, [j for j, _ in rows])
    counts = dict((await db.execute(select(ImportJob.status, func.count()).group_by(ImportJob.status))).all())
    return {"items": [ser_job(j, d, resolved.get(j.id)) for j, d in rows], "counts": counts}


@router.get("/{job_id}")
async def page_detail(job_id: str, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    job = await get_or_404(db, ImportJob, job_id, "page")
    doc = await db.get(Document, job.document_id)
    result = (await _resolved(db, [job]))[job.id]
    refs = await patient_refs(db)
    for entry in result.get("entries", []):
        name, phone = entry.get("name") or "", entry.get("phone") or ""
        candidates = find_candidates(name or None, f"{name} {phone}", refs) if (name or phone) else []
        entry["candidates"] = candidates
        entry["patient_id"] = confident_pick(candidates)
    return {**ser_job(job, doc, result), "result": result}


class DiaryEntry(BaseModel):
    entry_date: date = Field(alias="date")
    text: str = Field(min_length=1, max_length=8000)
    patient_id: uuid.UUID | None = None
    new_patient_name: str | None = Field(default=None, max_length=160)
    new_patient_phone: str | None = Field(default=None, max_length=20)
    teeth: list[int] = Field(default_factory=list, max_length=32)
    charged: int | None = Field(default=None, ge=0, le=10_000_000)
    paid: int | None = Field(default=None, ge=0, le=10_000_000)


class FilePage(BaseModel):
    entries: list[DiaryEntry] = Field(min_length=1, max_length=200)


async def _file_entry(db: AsyncSession, patient: Patient, e: DiaryEntry, doc: Document, user: User) -> Visit:
    """A diary line stays a diary line: kept word for word, with teeth and procedures pulled out for the chart and search.

    No bills are made, so old amounts never turn into dues today.
    """
    text = e.text.strip()
    _, done, planned = dental.structure_note(text)
    teeth = parse_teeth(e.teeth) or dental.extract_teeth(text)
    visit = Visit(
        id=uuid.uuid4(),
        patient_id=patient.id,
        visit_date=e.entry_date,
        source="diary",
        transcript=text,
        note={"diary": text, "charged": e.charged, "paid": e.paid, "planned": planned},
        teeth=teeth,
        procedures=done,
        medications=[],
        summary={"en": diary.summary_line(done, teeth)},
        document_id=doc.id if doc else None,
        created_by=user.id,
    )
    alerts = dental.extract_alerts(text)
    if alerts:
        patient.alerts = merge_alerts(patient.alerts, alerts)
    visit.embedding = await asyncio.to_thread(embed, f"{patient.name}. {visit_text(visit)}")
    db.add(visit)
    return visit


@router.post("/{job_id}/file")
async def file_page(job_id: str, body: FilePage, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    job = await get_or_404(db, ImportJob, job_id, "page")
    if job.status == "done":
        raise HTTPException(409, "This page is already filed")
    doc = await db.get(Document, job.document_id)
    today = config.clinic_today()
    people: dict[tuple[str, str], Patient] = {}
    visits = []
    for n, e in enumerate(body.entries, 1):
        if e.entry_date > today:
            raise HTTPException(400, f"Entry {n}: the date is in the future")
        if e.patient_id:
            patient = await get_or_404(db, Patient, e.patient_id, "patient")
        elif (e.new_patient_name or "").strip():
            # The same new person written twice on one page becomes one patient, not two.
            key = (norm_name(e.new_patient_name), normalize_phone(e.new_patient_phone) or "")
            patient = people.get(key)
            if patient is None:
                patient = new_patient(PatientBody(name=e.new_patient_name.strip(), phone=e.new_patient_phone or None))
                db.add(patient)
                await db.flush()
                people[key] = patient
        else:
            raise HTTPException(400, f"Entry {n}: choose the patient, or remove the entry")
        visits.append(await _file_entry(db, patient, e, doc, user))
    job.status = "done"
    job.error = None
    job.result = {**(job.result or {}), "last_date": body.entries[-1].entry_date.isoformat(), "filed": len(visits)}
    await db.commit()
    return {"filed": len(visits), "new_patients": len(people), "visits": [ser_visit(v) for v in visits]}


@router.post("/{job_id}/skip")
async def skip(job_id: str, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    job = await get_or_404(db, ImportJob, job_id, "page")
    if job.status == "done":
        raise HTTPException(409, "This page is already filed")
    job.status = "skipped"
    await db.commit()
    return {"ok": True}


@router.post("/{job_id}/retry")
async def retry(job_id: str, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    job = await get_or_404(db, ImportJob, job_id, "page")
    if job.status == "done":
        raise HTTPException(409, "This page is already filed")
    job.status = "queued"
    job.error = None
    await db.commit()
    jobs.kick_imports()
    return {"ok": True}
