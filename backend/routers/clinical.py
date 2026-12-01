import asyncio
import uuid
from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import ai_adapter
import config
import dental
import storage
from common import (
    as_uuid,
    first_name,
    get_or_404,
    merge_alerts,
    parse_teeth,
    patient_refs,
    read_upload,
    ser_visit,
    store_document,
    visit_text,
)
from database import get_db
from embeddings import embed
from matching import confident_pick, find_candidates
from models import Appointment, Bill, Document, LabCase, Patient, Payment, Prescription, User, VoiceDraft, Visit
from routers.patients import PatientBody, new_patient
from security import require_doctor, require_staff

router = APIRouter(prefix="/api", tags=["clinical"])


class Med(BaseModel):
    drug: str = Field(max_length=120)
    dose: str = Field(default="", max_length=60)
    frequency: str = Field(default="", max_length=60)
    days: int | None = Field(default=None, ge=0, le=365)
    notes: str = Field(default="", max_length=200)


class Alert(BaseModel):
    label: str = Field(max_length=80)
    severity: str = "medium"


class NextAppt(BaseModel):
    date: date
    time: str | None = None
    reason: str = Field(default="Review", max_length=200)


class BillItem(BaseModel):
    label: str = Field(max_length=120)
    amount: int = Field(ge=0, le=10_000_000)
    status: str = "quoted"


class LabItem(BaseModel):
    work: str = Field(max_length=80)
    teeth: list[int] = []
    shade: str = Field(default="", max_length=20)
    lab_name: str = Field(default="", max_length=120)
    due_on: date | None = None


class VisitBody(BaseModel):
    patient_id: uuid.UUID | None = None
    new_patient: PatientBody | None = None
    visit_date: date | None = None
    transcript: str = Field(default="", max_length=20000)
    note: dict = {}
    teeth: list[int] = []
    procedures: list[str] = []
    planned_procedures: list[str] = []
    medications: list[Med] = []
    alerts: list[Alert] = []
    next_appointment: NextAppt | None = None
    billing: list[BillItem] = []
    lab_work: list[LabItem] = []
    advice: str = Field(default="", max_length=2000)


NOTE_KEYS = ("chief_complaint", "findings", "diagnosis", "treatment_done", "plan")


def ser_draft(d: VoiceDraft) -> dict:
    return {
        "id": str(d.id),
        "status": d.status,
        "transcript": d.transcript,
        "intent": d.intent,
        "patient_id": str(d.patient_id) if d.patient_id else None,
        "heard_name": d.heard_name,
        "candidates": d.candidates or [],
        "data": d.data or {},
        "answer": d.answer,
        "language": d.language,
        "audio_url": f"/api/documents/{d.audio_document_id}/file" if d.audio_document_id else None,
        "error": d.error,
        "created_at": d.created_at.isoformat() if d.created_at else None,
        "ai": ai_adapter.enabled(),
    }


async def search_notes(db: AsyncSession, question: str, patient_id: uuid.UUID | None, k: int = 6) -> list[dict]:
    vec = await asyncio.to_thread(embed, question)
    stmt = select(Visit, Patient.name).join(Patient, Patient.id == Visit.patient_id).where(Visit.embedding.is_not(None))
    if patient_id:
        stmt = stmt.where(Visit.patient_id == patient_id)
    rows = (await db.execute(stmt.order_by(Visit.embedding.cosine_distance(vec)).limit(k))).all()
    return [
        {
            "visit_id": str(v.id),
            "patient_id": str(v.patient_id),
            "patient_name": name,
            "date": v.visit_date.isoformat(),
            "text": visit_text(v),
        }
        for v, name in rows
    ]


async def _analyze_into_draft(db: AsyncSession, draft: VoiceDraft, transcript: str, hint: uuid.UUID | None) -> None:
    data = await ai_adapter.analyze(transcript, config.clinic_today())
    refs = await patient_refs(db)
    candidates = find_candidates(data.get("patient_name"), transcript, refs)
    picked = str(hint) if hint else confident_pick(candidates)
    draft.transcript = transcript
    draft.intent = data.get("intent", "note")
    draft.heard_name = data.get("patient_name")
    draft.candidates = candidates
    draft.patient_id = uuid.UUID(picked) if picked else None
    draft.data = data
    draft.status = "ready"
    draft.error = None
    if draft.intent == "question":
        scope = draft.patient_id if (hint or picked) else None
        notes = await search_notes(db, transcript, scope)
        draft.answer = await ai_adapter.answer_question(transcript, notes)
        draft.data = {**data, "sources": notes}


@router.post("/voice")
async def voice(
    audio: UploadFile | None = File(None),
    text: str | None = Form(None),
    patient_id: str | None = Form(None),
    language: str | None = Form(None),
    user: User = Depends(require_doctor),
    db: AsyncSession = Depends(get_db),
):
    hint = as_uuid(patient_id, "patient") if patient_id else None
    if hint and not await db.get(Patient, hint):
        raise HTTPException(404, "Unknown patient")
    draft = VoiceDraft(id=uuid.uuid4(), created_by=user.id, language=language)
    if audio is not None:
        data = await read_upload(audio, 25)
        mime = storage.sniff_mime(data, audio.content_type, audio.filename)
        if not mime or not mime.startswith("audio/") and mime != "video/webm":
            raise HTTPException(415, "That does not look like an audio recording")
        mime = "audio/webm" if mime == "video/webm" else mime
        doc = store_document(db, data, mime, kind="audio", patient_id=hint, user=user, title="Dictation",
                             filename=audio.filename or "dictation.webm")
        await db.flush()
        draft.audio_document_id = doc.id
        try:
            transcript = await ai_adapter.transcribe(data, audio.filename or "dictation.webm", mime, language)
        except ai_adapter.AIUnavailable as exc:
            draft.status = "failed"
            draft.error = str(exc)
            draft.patient_id = hint
            db.add(draft)
            await db.commit()
            return ser_draft(draft)
        except Exception as exc:
            draft.status = "failed"
            draft.error = f"Transcription failed: {str(exc)[:200]}"
            draft.patient_id = hint
            db.add(draft)
            await db.commit()
            return ser_draft(draft)
    elif text and text.strip():
        transcript = text.strip()[:20000]
    else:
        raise HTTPException(400, "Record something or type a note")
    await _analyze_into_draft(db, draft, transcript, hint)
    db.add(draft)
    await db.commit()
    return ser_draft(draft)


@router.get("/drafts")
async def list_drafts(user: User = Depends(require_doctor), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(VoiceDraft).order_by(VoiceDraft.created_at.desc()).limit(50))).scalars().all()
    return [ser_draft(d) for d in rows]


class RetryBody(BaseModel):
    text: str | None = Field(default=None, max_length=20000)


@router.post("/drafts/{draft_id}/retry")
async def retry_draft(draft_id: str, body: RetryBody, user: User = Depends(require_doctor), db: AsyncSession = Depends(get_db)):
    draft = await get_or_404(db, VoiceDraft, draft_id, "draft")
    transcript = (body.text or "").strip()
    if not transcript:
        if not draft.audio_document_id:
            raise HTTPException(400, "Nothing to retry")
        doc = await db.get(Document, draft.audio_document_id)
        try:
            transcript = await ai_adapter.transcribe(storage.get(doc.blob_key), doc.filename or "dictation.webm", doc.mime, draft.language)
        except ai_adapter.AIUnavailable as exc:
            raise HTTPException(503, str(exc))
    await _analyze_into_draft(db, draft, transcript, draft.patient_id)
    await db.commit()
    return ser_draft(draft)


@router.delete("/drafts/{draft_id}")
async def discard_draft(draft_id: str, user: User = Depends(require_doctor), db: AsyncSession = Depends(get_db)):
    draft = await get_or_404(db, VoiceDraft, draft_id, "draft")
    if draft.audio_document_id:
        doc = await db.get(Document, draft.audio_document_id)
        if doc:
            storage.remove(doc.blob_key)
            await db.delete(doc)
    await db.delete(draft)
    await db.commit()
    return {"ok": True}


def _next_visit_text(appt: Appointment | None) -> str | None:
    if not appt:
        return None
    local = appt.starts_at.astimezone(config.CLINIC_TZ)
    return local.strftime("%A %d %B, %I:%M %p").replace(" 0", " ")


async def create_visit(db: AsyncSession, body: VisitBody, user: User, source: str,
                       audio_document_id: uuid.UUID | None = None, document_id: uuid.UUID | None = None,
                       summarize: bool = True) -> dict:
    if body.patient_id:
        patient = await get_or_404(db, Patient, body.patient_id, "patient")
    elif body.new_patient:
        patient = new_patient(body.new_patient)
        db.add(patient)
        await db.flush()
    else:
        raise HTTPException(400, "Choose the patient for this note")
    teeth = parse_teeth(body.teeth)
    procedures = [c for c in dict.fromkeys(body.procedures) if c in dental.PROCEDURE_LABELS]
    planned = [c for c in dict.fromkeys(body.planned_procedures) if c in dental.PROCEDURE_LABELS and c not in procedures]
    note = {k: str(body.note.get(k, "") or "")[:4000] for k in NOTE_KEYS}
    note["planned"] = planned
    meds = [m.model_dump() for m in body.medications if m.drug.strip()]
    visit = Visit(
        id=uuid.uuid4(),
        patient_id=patient.id,
        visit_date=body.visit_date or config.clinic_today(),
        source=source,
        transcript=body.transcript,
        note=note,
        teeth=teeth,
        procedures=procedures,
        medications=meds,
        summary={},
        audio_document_id=audio_document_id,
        document_id=document_id,
        created_by=user.id,
    )
    db.add(visit)
    await db.flush()
    created: dict = {}
    if body.alerts:
        patient.alerts = merge_alerts(patient.alerts, [a.model_dump() for a in body.alerts])
    if meds or body.advice.strip():
        rx = Prescription(patient_id=patient.id, visit_id=visit.id, items=meds, advice=body.advice.strip() or None, created_by=user.id)
        db.add(rx)
        await db.flush()
        created["prescription_id"] = str(rx.id)
    appt = None
    if body.next_appointment:
        hh, mm = 10, 0
        if body.next_appointment.time and ":" in body.next_appointment.time:
            try:
                hh, mm = (int(x) for x in body.next_appointment.time.split(":")[:2])
            except ValueError:
                pass
        starts = datetime.combine(body.next_appointment.date, time(hh % 24, mm % 60), tzinfo=config.CLINIC_TZ)
        appt = Appointment(patient_id=patient.id, starts_at=starts, reason=body.next_appointment.reason or "Review",
                           status="booked", created_by=user.id)
        db.add(appt)
        await db.flush()
        created["appointment_id"] = str(appt.id)
    items = [b for b in body.billing if b.amount > 0]
    if items:
        # "Quoted 6000 for RCT, collected 1500" is one 6000 charge with 1500 paid, not two charges.
        quoted_labels = {b.label.strip().lower() for b in items if b.status != "collected"}
        lines = [b for b in items if b.status != "collected" or b.label.strip().lower() not in quoted_labels]
        bill = Bill(patient_id=patient.id, visit_id=visit.id, items=[{"label": b.label, "amount": b.amount} for b in lines],
                    total=sum(b.amount for b in lines), created_by=user.id)
        db.add(bill)
        await db.flush()
        collected = min(sum(b.amount for b in items if b.status == "collected"), bill.total)
        if collected:
            db.add(Payment(bill_id=bill.id, patient_id=patient.id, amount=collected, method="cash", recorded_by=user.id))
        created["bill_id"] = str(bill.id)
    lab_ids = []
    for lab in body.lab_work:
        case = LabCase(patient_id=patient.id, lab_name=lab.lab_name, work=lab.work, teeth=parse_teeth(lab.teeth) or teeth,
                       shade=lab.shade or None, sent_on=config.clinic_today(),
                       due_on=lab.due_on or config.clinic_today() + timedelta(days=7))
        db.add(case)
        await db.flush()
        lab_ids.append(str(case.id))
    if lab_ids:
        created["lab_case_ids"] = lab_ids
    if summarize:
        visit.summary = await ai_adapter.patient_summary(
            note, procedures, teeth, meds, _next_visit_text(appt), patient.language or "en", first_name(patient.name)
        )
    else:
        visit.summary = {"en": dental.summary_template(note, procedures, teeth, meds, _next_visit_text(appt))}
    visit.embedding = await asyncio.to_thread(embed, f"{patient.name}. {visit_text(visit)}")
    await db.commit()
    return {"visit": ser_visit(visit), "patient_id": str(patient.id), "created": created}


@router.post("/drafts/{draft_id}/approve")
async def approve_draft(draft_id: str, body: VisitBody, user: User = Depends(require_doctor), db: AsyncSession = Depends(get_db)):
    draft = await get_or_404(db, VoiceDraft, draft_id, "draft")
    result = await create_visit(db, body, user, "voice", audio_document_id=draft.audio_document_id)
    if draft.audio_document_id:
        doc = await db.get(Document, draft.audio_document_id)
        if doc and not doc.patient_id:
            doc.patient_id = uuid.UUID(result["patient_id"])
    await db.delete(draft)
    await db.commit()
    return result


@router.post("/visits")
async def add_visit(body: VisitBody, user: User = Depends(require_doctor), db: AsyncSession = Depends(get_db)):
    return await create_visit(db, body, user, "typed")


class VisitPatch(BaseModel):
    visit_date: date | None = None
    note: dict | None = None
    teeth: list[int] | None = None
    procedures: list[str] | None = None
    medications: list[Med] | None = None
    summary: dict | None = None


@router.patch("/visits/{visit_id}")
async def edit_visit(visit_id: str, body: VisitPatch, user: User = Depends(require_doctor), db: AsyncSession = Depends(get_db)):
    v = await get_or_404(db, Visit, visit_id, "visit")
    if body.visit_date:
        v.visit_date = body.visit_date
    if body.note is not None:
        v.note = {**(v.note or {}), **{k: str(body.note.get(k, "") or "")[:4000] for k in NOTE_KEYS if k in body.note}}
    if body.teeth is not None:
        v.teeth = parse_teeth(body.teeth)
    if body.procedures is not None:
        v.procedures = [c for c in dict.fromkeys(body.procedures) if c in dental.PROCEDURE_LABELS]
    if body.medications is not None:
        v.medications = [m.model_dump() for m in body.medications]
    if body.summary is not None:
        v.summary = {k: str(val)[:4000] for k, val in body.summary.items() if k in ai_adapter.LANGUAGES}
    patient = await db.get(Patient, v.patient_id)
    v.embedding = await asyncio.to_thread(embed, f"{patient.name}. {visit_text(v)}")
    await db.commit()
    return ser_visit(v)


@router.post("/visits/{visit_id}/summary")
async def regenerate_summary(visit_id: str, user: User = Depends(require_doctor), db: AsyncSession = Depends(get_db)):
    v = await get_or_404(db, Visit, visit_id, "visit")
    if v.source == "diary":
        raise HTTPException(400, "Old diary entries keep their original wording")
    patient = await db.get(Patient, v.patient_id)
    appt = await db.scalar(
        select(Appointment).where(Appointment.patient_id == v.patient_id, Appointment.starts_at >= datetime.now(config.CLINIC_TZ))
        .order_by(Appointment.starts_at).limit(1)
    )
    v.summary = await ai_adapter.patient_summary(
        v.note or {}, v.procedures or [], v.teeth or [], v.medications or [], _next_visit_text(appt),
        patient.language or "en", first_name(patient.name),
    )
    await db.commit()
    return ser_visit(v)


@router.delete("/visits/{visit_id}")
async def delete_visit(visit_id: str, user: User = Depends(require_doctor), db: AsyncSession = Depends(get_db)):
    v = await get_or_404(db, Visit, visit_id, "visit")
    await db.delete(v)
    await db.commit()
    return {"ok": True}


class AskBody(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    patient_id: uuid.UUID | None = None


@router.post("/ask")
async def ask(body: AskBody, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    scope = body.patient_id
    if not scope:
        refs = await patient_refs(db)
        picked = confident_pick(find_candidates(None, body.question, refs))
        scope = uuid.UUID(picked) if picked else None
    notes = await search_notes(db, body.question, scope)
    answer = await ai_adapter.answer_question(body.question, notes)
    return {"answer": answer, "sources": notes, "scoped_to": str(scope) if scope else None}


class RxBody(BaseModel):
    patient_id: uuid.UUID
    visit_id: uuid.UUID | None = None
    items: list[Med] = []
    advice: str = Field(default="", max_length=2000)


@router.post("/prescriptions")
async def add_prescription(body: RxBody, user: User = Depends(require_doctor), db: AsyncSession = Depends(get_db)):
    await get_or_404(db, Patient, body.patient_id, "patient")
    rx = Prescription(patient_id=body.patient_id, visit_id=body.visit_id, items=[m.model_dump() for m in body.items],
                      advice=body.advice or None, created_by=user.id)
    db.add(rx)
    await db.commit()
    return {"id": str(rx.id)}
