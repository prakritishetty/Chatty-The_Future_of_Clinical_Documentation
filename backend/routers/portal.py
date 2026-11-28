from datetime import date, datetime, time, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

import config
import storage
from common import (
    bills_with_payments,
    clinic_settings,
    get_or_404,
    merge_alerts,
    read_upload,
    ser_bill,
    ser_document,
    ser_task,
    ser_visit,
    store_document,
)
from database import get_db
from models import Appointment, Bill, Document, Patient, Payment, Prescription, Task, User, Visit
from routers.desk import upi_for_bill
from security import require_patient

router = APIRouter(prefix="/api/portal", tags=["patient portal"])

PATIENT_KINDS = {"report", "photo", "radiograph", "prescription", "other"}
HISTORY_FLAGS = {
    "diabetes": ("Diabetic", "medium"),
    "high_bp": ("High BP", "medium"),
    "heart": ("Heart condition", "high"),
    "blood_thinners": ("Blood thinner", "high"),
    "pregnant": ("Pregnant", "high"),
    "asthma": ("Asthma", "medium"),
    "epilepsy": ("Epilepsy", "medium"),
    "thyroid": ("Thyroid", "low"),
    "bleeding_disorder": ("Bleeding disorder", "high"),
    "bisphosphonates": ("Bisphosphonates", "high"),
}


async def _me(user: User, db: AsyncSession) -> Patient:
    if not user.patient_id:
        raise HTTPException(403, "No patient record is linked to this account")
    return await get_or_404(db, Patient, user.patient_id, "patient")


def _appt(a: Appointment) -> dict:
    return {"id": str(a.id), "starts_at": a.starts_at.isoformat(), "reason": a.reason, "status": a.status,
            "duration_min": a.duration_min}


@router.get("/home")
async def home(user: User = Depends(require_patient), db: AsyncSession = Depends(get_db)):
    p = await _me(user, db)
    now = datetime.now(timezone.utc)
    upcoming = (await db.execute(
        select(Appointment).where(Appointment.patient_id == p.id, Appointment.status.in_(["booked", "requested"]),
                                  or_(Appointment.starts_at >= now, Appointment.status == "requested"))
        .order_by(Appointment.starts_at).limit(3)
    )).scalars().all()
    tasks = (await db.execute(select(Task).where(Task.patient_id == p.id, Task.status == "open").order_by(Task.created_at))).scalars().all()
    latest = await db.scalar(select(Visit).where(Visit.patient_id == p.id).order_by(Visit.visit_date.desc(), Visit.created_at.desc()).limit(1))
    bills = (await db.execute(select(Bill).where(Bill.patient_id == p.id))).scalars().all()
    pays = await bills_with_payments(db, bills)
    due = sum(ser_bill(b, pays[b.id])["due"] for b in bills)
    s = await clinic_settings(db)
    return {
        "patient": {"id": str(p.id), "name": p.name, "language": p.language},
        "clinic": {"name": s["clinic_name"], "phone": s["clinic_phone"], "address": s["clinic_address"], "doctor": s["doctor_name"]},
        "upcoming": [_appt(a) for a in upcoming],
        "tasks": [ser_task(t) for t in tasks],
        "latest_visit": ser_visit(latest, staff=False) if latest else None,
        "due": due,
        "history_done": bool(p.medical_history),
    }


@router.get("/visits")
async def visits(user: User = Depends(require_patient), db: AsyncSession = Depends(get_db)):
    p = await _me(user, db)
    rows = (await db.execute(select(Visit).where(Visit.patient_id == p.id).order_by(Visit.visit_date.desc()))).scalars().all()
    rx = (await db.execute(select(Prescription).where(Prescription.patient_id == p.id))).scalars().all()
    by_visit = {r.visit_id: {"items": r.items, "advice": r.advice} for r in rx if r.visit_id}
    out = []
    for v in rows:
        item = ser_visit(v, staff=False)
        item["prescription"] = by_visit.get(v.id)
        out.append(item)
    return out


@router.get("/documents")
async def documents(user: User = Depends(require_patient), db: AsyncSession = Depends(get_db)):
    p = await _me(user, db)
    rows = (await db.execute(
        select(Document).where(
            Document.patient_id == p.id,
            Document.kind != "audio",
            or_(Document.visible_to_patient.is_(True), Document.uploaded_via == "patient"),
        ).order_by(Document.created_at.desc())
    )).scalars().all()
    return [ser_document(d) for d in rows]


@router.post("/documents")
async def upload(
    file: UploadFile = File(...),
    kind: str = Form("report"),
    title: str = Form("", max_length=200),
    task_id: str | None = Form(None),
    user: User = Depends(require_patient),
    db: AsyncSession = Depends(get_db),
):
    p = await _me(user, db)
    if kind not in PATIENT_KINDS:
        raise HTTPException(400, "Unknown document type")
    data = await read_upload(file, config.MAX_UPLOAD_MB)
    mime = storage.sniff_mime(data, file.content_type, file.filename)
    if mime not in ("image/jpeg", "image/png", "image/webp", "image/heic", "application/pdf"):
        raise HTTPException(415, "Please upload a photo or a PDF")
    task = None
    if task_id:
        task = await get_or_404(db, Task, task_id, "task")
        if task.patient_id != p.id:
            raise HTTPException(404, "Unknown task")
    doc = store_document(db, data, mime, kind=kind, patient_id=p.id, user=user, title=title or (task.title if task else file.filename or kind),
                         filename=file.filename, uploaded_via="patient", visible_to_patient=True)
    await db.flush()
    if task:
        task.status = "done"
        task.document_id = doc.id
        task.done_at = datetime.now(timezone.utc)
    await db.commit()
    return ser_document(doc)


@router.get("/bills")
async def bills(user: User = Depends(require_patient), db: AsyncSession = Depends(get_db)):
    p = await _me(user, db)
    rows = (await db.execute(select(Bill).where(Bill.patient_id == p.id).order_by(Bill.created_at.desc()))).scalars().all()
    pays = await bills_with_payments(db, rows)
    return [ser_bill(b, pays.get(b.id, [])) for b in rows]


@router.get("/bills/{bill_id}/upi")
async def bill_upi(bill_id: str, user: User = Depends(require_patient), db: AsyncSession = Depends(get_db)):
    p = await _me(user, db)
    bill = await get_or_404(db, Bill, bill_id, "bill")
    if bill.patient_id != p.id:
        raise HTTPException(404, "Unknown bill")
    return await upi_for_bill(db, bill)


class ClaimBody(BaseModel):
    amount: int = Field(gt=0, le=10_000_000)
    reference: str = Field(min_length=4, max_length=80)


@router.post("/bills/{bill_id}/claim")
async def claim_payment(bill_id: str, body: ClaimBody, user: User = Depends(require_patient), db: AsyncSession = Depends(get_db)):
    p = await _me(user, db)
    bill = await get_or_404(db, Bill, bill_id, "bill")
    if bill.patient_id != p.id:
        raise HTTPException(404, "Unknown bill")
    db.add(Payment(bill_id=bill.id, patient_id=p.id, amount=body.amount, method="upi", reference=body.reference.strip(),
                   status="claimed"))
    await db.commit()
    return {"ok": True}


@router.get("/appointments")
async def appointments(user: User = Depends(require_patient), db: AsyncSession = Depends(get_db)):
    p = await _me(user, db)
    rows = (await db.execute(select(Appointment).where(Appointment.patient_id == p.id).order_by(Appointment.starts_at.desc()))).scalars().all()
    return [_appt(a) for a in rows]


class RequestBody(BaseModel):
    preferred_date: date
    preferred_time: str = Field(default="10:00", pattern=r"^\d{2}:\d{2}$")
    reason: str = Field(default="Check-up", max_length=200)


@router.post("/appointments")
async def request_appointment(body: RequestBody, user: User = Depends(require_patient), db: AsyncSession = Depends(get_db)):
    p = await _me(user, db)
    if body.preferred_date < config.clinic_today():
        raise HTTPException(400, "Pick a date from today onwards")
    hh, mm = (int(x) for x in body.preferred_time.split(":"))
    starts = datetime.combine(body.preferred_date, time(min(hh, 23), min(mm, 59)), tzinfo=config.CLINIC_TZ)
    pending = await db.scalar(select(Appointment).where(Appointment.patient_id == p.id, Appointment.status == "requested"))
    if pending:
        raise HTTPException(409, "You already have a request waiting. The clinic will confirm it soon.")
    a = Appointment(patient_id=p.id, starts_at=starts, reason=body.reason, status="requested")
    db.add(a)
    await db.commit()
    return _appt(a)


class HistoryBody(BaseModel):
    flags: dict[str, bool] = {}
    allergies: str = Field(default="", max_length=300)
    medicines: str = Field(default="", max_length=500)
    other: str = Field(default="", max_length=1000)


@router.get("/history")
async def get_history(user: User = Depends(require_patient), db: AsyncSession = Depends(get_db)):
    p = await _me(user, db)
    return {"history": p.medical_history or {}, "flags": {k: v[0] for k, v in HISTORY_FLAGS.items()}}


@router.put("/history")
async def put_history(body: HistoryBody, user: User = Depends(require_patient), db: AsyncSession = Depends(get_db)):
    p = await _me(user, db)
    flags = {k: bool(v) for k, v in body.flags.items() if k in HISTORY_FLAGS}
    p.medical_history = {"flags": flags, "allergies": body.allergies.strip(), "medicines": body.medicines.strip(),
                         "other": body.other.strip(), "updated_at": datetime.now(timezone.utc).isoformat()}
    new_alerts = [{"label": HISTORY_FLAGS[k][0], "severity": HISTORY_FLAGS[k][1]} for k, on in flags.items() if on]
    if body.allergies.strip() and body.allergies.strip().lower() not in ("no", "none", "nil", "na", "n/a"):
        new_alerts.append({"label": f"Allergic to {body.allergies.strip()[:60]}", "severity": "high"})
    p.alerts = merge_alerts(p.alerts, new_alerts)
    tasks = (await db.execute(select(Task).where(Task.patient_id == p.id, Task.kind == "history", Task.status == "open"))).scalars().all()
    for t in tasks:
        t.status = "done"
        t.done_at = datetime.now(timezone.utc)
    await db.commit()
    return {"history": p.medical_history, "alerts": p.alerts}


class ProfileBody(BaseModel):
    language: str


@router.patch("/profile")
async def profile(body: ProfileBody, user: User = Depends(require_patient), db: AsyncSession = Depends(get_db)):
    p = await _me(user, db)
    if body.language not in ("en", "hi", "kn", "ta", "te", "mr", "ml", "bn", "gu"):
        raise HTTPException(400, "Unsupported language")
    p.language = body.language
    await db.commit()
    return {"language": p.language}
