import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

import dental
from common import (
    as_uuid,
    balances,
    bills_with_payments,
    get_or_404,
    last_visits,
    ser_bill,
    ser_document,
    ser_lab,
    ser_patient,
    ser_task,
    ser_visit,
)
from database import get_db
from models import (
    Appointment,
    Bill,
    Document,
    LabCase,
    Patient,
    Payment,
    Prescription,
    ScanJob,
    ShadeReading,
    Task,
    User,
    Visit,
)
from security import new_invite_code, normalize_phone, require_staff, sha256_hex

router = APIRouter(prefix="/api/patients", tags=["patients"])

LANGS = {"en", "hi", "kn", "ta", "te", "mr", "ml", "bn", "gu"}


class PatientBody(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    phone: str | None = Field(default=None, max_length=20)
    age: int | None = Field(default=None, ge=0, le=120)
    sex: str | None = Field(default=None, max_length=10)
    language: str = "en"
    address: str | None = Field(default=None, max_length=500)
    file_no: str | None = Field(default=None, max_length=40)
    notes: str | None = Field(default=None, max_length=4000)


class PatientPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    phone: str | None = Field(default=None, max_length=20)
    age: int | None = Field(default=None, ge=0, le=120)
    sex: str | None = Field(default=None, max_length=10)
    language: str | None = None
    address: str | None = Field(default=None, max_length=500)
    file_no: str | None = Field(default=None, max_length=40)
    notes: str | None = Field(default=None, max_length=4000)
    alerts: list[dict] | None = None
    medical_history: dict | None = None
    archived: bool | None = None


def _clean_alerts(alerts: list[dict]) -> list[dict]:
    out = []
    for a in alerts[:30]:
        label = str(a.get("label", "")).strip()[:80]
        if label:
            sev = a.get("severity") if a.get("severity") in ("high", "medium", "low") else "medium"
            out.append({"label": label, "severity": sev})
    return out


def new_patient(body: PatientBody) -> Patient:
    return Patient(
        name=body.name.strip(),
        phone=normalize_phone(body.phone),
        age=body.age,
        sex=body.sex,
        language=body.language if body.language in LANGS else "en",
        address=body.address,
        file_no=(body.file_no or "").strip() or None,
        notes=body.notes,
        alerts=[],
        medical_history={},
    )


@router.get("")
async def list_patients(
    q: str = Query("", max_length=80),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: User = Depends(require_staff),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Patient).where(Patient.archived.is_(False))
    term = q.strip().lower()
    if term:
        digits = "".join(ch for ch in term if ch.isdigit())
        conds = [func.lower(Patient.name).contains(term), func.lower(Patient.file_no) == term]
        if len(digits) >= 4:
            conds.append(Patient.phone.contains(digits))
        stmt = stmt.where(or_(*conds))
    stmt = stmt.order_by(Patient.updated_at.desc()).limit(limit).offset(offset)
    patients = (await db.execute(stmt)).scalars().all()
    ids = [p.id for p in patients]
    last = await last_visits(db, ids)
    dues = await balances(db, ids)
    app_users = set((await db.execute(select(User.patient_id).where(User.patient_id.in_(ids), User.password_hash.is_not(None)))).scalars().all()) if ids else set()
    total = await db.scalar(select(func.count()).select_from(Patient).where(Patient.archived.is_(False)))
    return {
        "total": total,
        "items": [
            ser_patient(p, {
                "last_visit": last[p.id].isoformat() if p.id in last else None,
                "balance": dues.get(p.id, 0),
                "has_app": p.id in app_users,
            })
            for p in patients
        ],
    }


@router.post("")
async def create_patient(body: PatientBody, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    p = new_patient(body)
    db.add(p)
    await db.commit()
    return ser_patient(p, {"last_visit": None, "balance": 0, "has_app": False})


@router.get("/{patient_id}")
async def get_patient(patient_id: str, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    p = await get_or_404(db, Patient, patient_id, "patient")
    last = await last_visits(db, [p.id])
    due = (await balances(db, [p.id])).get(p.id, 0)
    account = await db.scalar(select(User).where(User.patient_id == p.id))
    open_tasks = await db.scalar(select(func.count()).select_from(Task).where(Task.patient_id == p.id, Task.status == "open"))
    return ser_patient(p, {
        "last_visit": last[p.id].isoformat() if p.id in last else None,
        "balance": due,
        "has_app": bool(account and account.password_hash),
        "invited": bool(account and account.invite_hash),
        "open_tasks": open_tasks,
    })


@router.patch("/{patient_id}")
async def update_patient(patient_id: str, body: PatientPatch, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    p = await get_or_404(db, Patient, patient_id, "patient")
    data = body.model_dump(exclude_unset=True)
    if "phone" in data:
        data["phone"] = normalize_phone(data["phone"])
    if "language" in data and data["language"] not in LANGS:
        data.pop("language")
    if "alerts" in data and data["alerts"] is not None:
        data["alerts"] = _clean_alerts(data["alerts"])
    for key, value in data.items():
        if value is not None or key in ("age", "address", "notes", "file_no", "sex"):
            setattr(p, key, value)
    await db.commit()
    await db.refresh(p)
    return ser_patient(p)


@router.get("/{patient_id}/visits")
async def patient_visits(patient_id: str, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    pid = as_uuid(patient_id, "patient")
    rows = (await db.execute(
        select(Visit).where(Visit.patient_id == pid).order_by(Visit.visit_date.desc(), Visit.created_at.desc())
    )).scalars().all()
    return [ser_visit(v) for v in rows]


@router.get("/{patient_id}/documents")
async def patient_documents(
    patient_id: str, kind: str | None = None, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)
):
    pid = as_uuid(patient_id, "patient")
    stmt = select(Document).where(Document.patient_id == pid, Document.kind != "audio")
    if kind:
        stmt = stmt.where(Document.kind == kind)
    rows = (await db.execute(stmt.order_by(Document.taken_on.desc().nulls_last(), Document.created_at.desc()))).scalars().all()
    return [ser_document(d) for d in rows]


@router.get("/{patient_id}/related")
async def patient_related(patient_id: str, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    """Everything on the patient page that is not a visit or a file, in one round trip."""
    p = await get_or_404(db, Patient, patient_id, "patient")
    tasks = (await db.execute(select(Task).where(Task.patient_id == p.id).order_by(Task.created_at.desc()))).scalars().all()
    bills = (await db.execute(select(Bill).where(Bill.patient_id == p.id).order_by(Bill.created_at.desc()))).scalars().all()
    pays = await bills_with_payments(db, bills)
    labs = (await db.execute(select(LabCase).where(LabCase.patient_id == p.id).order_by(LabCase.created_at.desc()))).scalars().all()
    appts = (await db.execute(select(Appointment).where(Appointment.patient_id == p.id).order_by(Appointment.starts_at.desc()))).scalars().all()
    rx = (await db.execute(select(Prescription).where(Prescription.patient_id == p.id).order_by(Prescription.created_at.desc()))).scalars().all()
    scans = (await db.execute(select(ScanJob).where(ScanJob.patient_id == p.id).order_by(ScanJob.created_at.desc()))).scalars().all()
    shades = (await db.execute(select(ShadeReading).where(ShadeReading.patient_id == p.id).order_by(ShadeReading.created_at.desc()))).scalars().all()
    return {
        "tasks": [ser_task(t, p.name) for t in tasks],
        "bills": [ser_bill(b, pays.get(b.id, []), p.name) for b in bills],
        "lab_cases": [ser_lab(c, p.name) for c in labs],
        "appointments": [
            {"id": str(a.id), "starts_at": a.starts_at.isoformat(), "duration_min": a.duration_min,
             "reason": a.reason, "status": a.status}
            for a in appts
        ],
        "prescriptions": [
            {"id": str(r.id), "visit_id": str(r.visit_id) if r.visit_id else None, "items": r.items,
             "advice": r.advice, "created_at": r.created_at.isoformat()}
            for r in rx
        ],
        "scans": [
            {"id": str(s.id), "status": s.status, "arch": s.arch, "kind": s.kind,
             "model_document_id": str(s.model_document_id) if s.model_document_id else None,
             "created_at": s.created_at.isoformat(), "metrics": s.metrics, "error": s.error}
            for s in scans
        ],
        "shades": [
            {"id": str(s.id), "tooth": s.tooth, "lab": {"L": s.L, "a": s.a, "b": s.b}, "matches": s.matches,
             "created_at": s.created_at.isoformat()}
            for s in shades
        ],
    }


@router.get("/{patient_id}/teeth")
async def tooth_chart(patient_id: str, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    """Per-tooth history: what was done, what is planned, which images show it."""
    pid = as_uuid(patient_id, "patient")
    teeth: dict[int, dict] = {}

    def slot(t: int) -> dict:
        return teeth.setdefault(t, {"tooth": t, "status": "noted", "events": []})

    visits = (await db.execute(select(Visit).where(Visit.patient_id == pid).order_by(Visit.visit_date))).scalars().all()
    for v in visits:
        done = [c for c in (v.procedures or []) if c not in ("consult", "xray")]
        planned = (v.note or {}).get("planned") or []
        text = (v.note or {}).get("treatment_done") or (v.note or {}).get("findings") or ""
        for t in v.teeth or []:
            s = slot(t)
            s["events"].append({
                "date": v.visit_date.isoformat(), "kind": "visit", "id": str(v.id),
                "procedures": [dental.PROCEDURE_LABELS.get(c, c) for c in done],
                "planned": [dental.PROCEDURE_LABELS.get(c, c) for c in planned], "text": text[:240],
            })
            if done:
                s["status"] = "extracted" if "extraction" in done else "treated"
            elif planned and s["status"] != "treated":
                s["status"] = "planned"
    docs = (await db.execute(select(Document).where(Document.patient_id == pid, func.cardinality(Document.teeth) > 0))).scalars().all()
    for d in docs:
        for t in d.teeth or []:
            slot(t)["events"].append({
                "date": (d.taken_on or d.created_at.date()).isoformat(), "kind": "document", "id": str(d.id),
                "doc_kind": d.kind, "subtype": d.subtype, "title": d.title, "thumb_url": ser_document(d)["thumb_url"],
            })
    labs = (await db.execute(select(LabCase).where(LabCase.patient_id == pid))).scalars().all()
    for c in labs:
        for t in c.teeth or []:
            slot(t)["events"].append({
                "date": (c.sent_on or c.created_at.date()).isoformat(), "kind": "lab", "id": str(c.id),
                "text": f"{c.work} ({c.status})" + (f", shade {c.shade}" if c.shade else ""),
            })
    for s in teeth.values():
        s["events"].sort(key=lambda e: e["date"], reverse=True)
    return {"teeth": sorted(teeth.values(), key=lambda s: s["tooth"])}


@router.get("/{patient_id}/timeline")
async def timeline(patient_id: str, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    pid = as_uuid(patient_id, "patient")
    events = []
    for v in (await db.execute(select(Visit).where(Visit.patient_id == pid))).scalars().all():
        events.append({"type": "visit", "date": v.visit_date.isoformat(), "at": v.created_at.isoformat(), "visit": ser_visit(v)})
    for d in (await db.execute(select(Document).where(Document.patient_id == pid, Document.kind.notin_(["audio", "scan_video"])))).scalars().all():
        events.append({"type": "document", "date": (d.taken_on or d.created_at.date()).isoformat(), "at": d.created_at.isoformat(), "document": ser_document(d)})
    for p in (await db.execute(select(Payment).where(Payment.patient_id == pid))).scalars().all():
        events.append({"type": "payment", "date": p.received_at.date().isoformat(), "at": p.received_at.isoformat(),
                       "payment": {"amount": p.amount, "method": p.method, "status": p.status}})
    events.sort(key=lambda e: (e["date"], e["at"]), reverse=True)
    return events


class InviteBody(BaseModel):
    days: int = Field(default=14, ge=1, le=60)


@router.post("/{patient_id}/invite")
async def invite_patient(patient_id: str, body: InviteBody, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    p = await get_or_404(db, Patient, patient_id, "patient")
    if not p.phone or len(p.phone) != 10:
        raise HTTPException(400, "Add the patient's 10-digit mobile number first; it becomes their login")
    account = await db.scalar(select(User).where(User.patient_id == p.id))
    clash = await db.scalar(select(User).where(User.username == p.phone))
    if clash and (account is None or clash.id != account.id):
        raise HTTPException(409, "Another account already uses this phone number")
    code = new_invite_code()
    if account is None:
        account = User(id=uuid.uuid4(), role="patient", name=p.name, username=p.phone, patient_id=p.id)
        db.add(account)
    account.username = p.phone
    account.invite_hash = sha256_hex(code)
    account.invite_expires_at = datetime.now(timezone.utc) + timedelta(days=body.days)
    account.is_active = True
    await db.commit()
    return {"username": p.phone, "code": code, "expires_at": account.invite_expires_at.isoformat(), "name": p.name}
