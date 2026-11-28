import uuid
from datetime import date, datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

import config
from common import (
    as_uuid,
    balances,
    bills_with_payments,
    clinic_settings,
    first_name,
    get_or_404,
    parse_teeth,
    qr_svg,
    ser_bill,
    ser_document,
    ser_lab,
    ser_task,
    upi_uri,
    visit_text,
    whatsapp_url,
)
from database import get_db
from models import (
    Appointment,
    Bill,
    Document,
    ImportJob,
    LabCase,
    Patient,
    Payment,
    Setting,
    Task,
    User,
    VoiceDraft,
    Visit,
)
from security import current_user, hash_password, normalize_username, require_doctor, require_staff, validate_password

router = APIRouter(prefix="/api", tags=["front desk"])

APPT_STATUSES = {"requested", "booked", "arrived", "done", "cancelled", "no_show"}
LAB_STATUSES = {"sent", "received", "fitted", "redo"}


def _local(dt: datetime) -> datetime:
    return dt.astimezone(config.CLINIC_TZ)


def ser_appt(a: Appointment, p: Patient | None) -> dict:
    return {
        "id": str(a.id),
        "patient_id": str(a.patient_id),
        "patient_name": p.name if p else None,
        "patient_phone": p.phone if p else None,
        "alerts": (p.alerts or []) if p else [],
        "starts_at": a.starts_at.isoformat(),
        "duration_min": a.duration_min,
        "reason": a.reason,
        "status": a.status,
        "notes": a.notes,
    }


def _day_bounds(day: date) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time(0, 0), tzinfo=config.CLINIC_TZ)
    return start, start + timedelta(days=1)


# ---------- Appointments ----------

class ApptBody(BaseModel):
    patient_id: uuid.UUID
    starts_at: datetime
    duration_min: int = Field(default=30, ge=5, le=480)
    reason: str = Field(default="", max_length=200)
    status: str = "booked"
    notes: str | None = Field(default=None, max_length=1000)


class ApptPatch(BaseModel):
    starts_at: datetime | None = None
    duration_min: int | None = Field(default=None, ge=5, le=480)
    reason: str | None = Field(default=None, max_length=200)
    status: str | None = None
    notes: str | None = Field(default=None, max_length=1000)


@router.get("/appointments")
async def list_appointments(
    start: date | None = None, days: int = Query(1, ge=1, le=62),
    user: User = Depends(require_staff), db: AsyncSession = Depends(get_db),
):
    first, _ = _day_bounds(start or config.clinic_today())
    last = first + timedelta(days=days)
    rows = (await db.execute(
        select(Appointment, Patient).join(Patient, Patient.id == Appointment.patient_id)
        .where(Appointment.starts_at >= first, Appointment.starts_at < last).order_by(Appointment.starts_at)
    )).all()
    requested = (await db.execute(
        select(Appointment, Patient).join(Patient, Patient.id == Appointment.patient_id)
        .where(Appointment.status == "requested").order_by(Appointment.created_at)
    )).all()
    return {
        "items": [ser_appt(a, p) for a, p in rows],
        "requests": [ser_appt(a, p) for a, p in requested],
    }


@router.post("/appointments")
async def create_appointment(body: ApptBody, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    p = await get_or_404(db, Patient, body.patient_id, "patient")
    if body.status not in APPT_STATUSES:
        raise HTTPException(400, "Unknown status")
    starts = body.starts_at if body.starts_at.tzinfo else body.starts_at.replace(tzinfo=config.CLINIC_TZ)
    a = Appointment(patient_id=p.id, starts_at=starts, duration_min=body.duration_min, reason=body.reason,
                    status=body.status, notes=body.notes, created_by=user.id)
    db.add(a)
    await db.commit()
    return ser_appt(a, p)


@router.patch("/appointments/{appt_id}")
async def update_appointment(appt_id: str, body: ApptPatch, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    a = await get_or_404(db, Appointment, appt_id, "appointment")
    data = body.model_dump(exclude_unset=True)
    if "status" in data and data["status"] not in APPT_STATUSES:
        raise HTTPException(400, "Unknown status")
    if data.get("starts_at") and not data["starts_at"].tzinfo:
        data["starts_at"] = data["starts_at"].replace(tzinfo=config.CLINIC_TZ)
    for key, value in data.items():
        if value is not None:
            setattr(a, key, value)
    await db.commit()
    return ser_appt(a, await db.get(Patient, a.patient_id))


@router.delete("/appointments/{appt_id}")
async def delete_appointment(appt_id: str, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    a = await get_or_404(db, Appointment, appt_id, "appointment")
    await db.delete(a)
    await db.commit()
    return {"ok": True}


@router.get("/appointments/{appt_id}/reminder")
async def appointment_reminder(appt_id: str, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    a = await get_or_404(db, Appointment, appt_id, "appointment")
    p = await db.get(Patient, a.patient_id)
    s = await clinic_settings(db)
    when = _local(a.starts_at).strftime("%A %d %B at %I:%M %p").replace(" 0", " ")
    text = (f"Hello {first_name(p.name)}, a reminder from {s['clinic_name']}: your appointment"
            f"{' for ' + a.reason if a.reason else ''} is on {when}. Reply YES to confirm or call us to reschedule.")
    return {"text": text, "whatsapp_url": whatsapp_url(p.phone, text)}


# ---------- Tasks (things we ask the patient to do) ----------

class TaskBody(BaseModel):
    patient_id: uuid.UUID
    title: str = Field(min_length=1, max_length=200)
    details: str | None = Field(default=None, max_length=2000)
    kind: str = "upload"
    due_on: date | None = None


@router.get("/tasks")
async def list_tasks(status: str | None = "open", user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    stmt = select(Task, Patient.name).join(Patient, Patient.id == Task.patient_id)
    if status:
        stmt = stmt.where(Task.status == status)
    rows = (await db.execute(stmt.order_by(Task.created_at.desc()).limit(200))).all()
    return [ser_task(t, name) for t, name in rows]


@router.post("/tasks")
async def create_task(body: TaskBody, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    p = await get_or_404(db, Patient, body.patient_id, "patient")
    if body.kind not in ("upload", "history", "todo"):
        raise HTTPException(400, "Unknown task type")
    t = Task(patient_id=p.id, title=body.title.strip(), details=body.details, kind=body.kind, due_on=body.due_on, created_by=user.id)
    db.add(t)
    await db.commit()
    return ser_task(t, p.name)


class TaskPatch(BaseModel):
    status: str


@router.patch("/tasks/{task_id}")
async def update_task(task_id: str, body: TaskPatch, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    t = await get_or_404(db, Task, task_id, "task")
    if body.status not in ("open", "done", "cancelled"):
        raise HTTPException(400, "Unknown status")
    t.status = body.status
    t.done_at = datetime.now(timezone.utc) if body.status == "done" else None
    await db.commit()
    return ser_task(t)


# ---------- Billing ----------

class BillLine(BaseModel):
    label: str = Field(min_length=1, max_length=120)
    amount: int = Field(ge=0, le=10_000_000)


class PaymentBody(BaseModel):
    amount: int = Field(gt=0, le=10_000_000)
    method: str = "cash"
    reference: str | None = Field(default=None, max_length=80)


class BillBody(BaseModel):
    patient_id: uuid.UUID
    items: list[BillLine] = Field(min_length=1)
    notes: str | None = Field(default=None, max_length=1000)
    payment: PaymentBody | None = None


@router.get("/bills")
async def list_bills(
    status: str | None = None, patient_id: str | None = None,
    user: User = Depends(require_staff), db: AsyncSession = Depends(get_db),
):
    stmt = select(Bill, Patient.name).join(Patient, Patient.id == Bill.patient_id)
    if patient_id:
        stmt = stmt.where(Bill.patient_id == as_uuid(patient_id, "patient"))
    rows = (await db.execute(stmt.order_by(Bill.created_at.desc()).limit(300))).all()
    pays = await bills_with_payments(db, [b for b, _ in rows])
    out = [ser_bill(b, pays.get(b.id, []), name) for b, name in rows]
    if status == "due":
        out = [b for b in out if b["due"] > 0]
    elif status == "claimed":
        out = [b for b in out if b["claimed"] > 0]
    today_start, today_end = _day_bounds(config.clinic_today())
    collected_today = await db.scalar(
        select(func.coalesce(func.sum(Payment.amount), 0)).where(
            Payment.status == "confirmed", Payment.received_at >= today_start, Payment.received_at < today_end)
    )
    return {"items": out, "collected_today": int(collected_today or 0), "outstanding": sum(b["due"] for b in out)}


@router.post("/bills")
async def create_bill(body: BillBody, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    p = await get_or_404(db, Patient, body.patient_id, "patient")
    bill = Bill(patient_id=p.id, items=[i.model_dump() for i in body.items], total=sum(i.amount for i in body.items),
                notes=body.notes, created_by=user.id)
    db.add(bill)
    await db.flush()
    pays = []
    if body.payment:
        pay = Payment(bill_id=bill.id, patient_id=p.id, amount=min(body.payment.amount, bill.total),
                      method=body.payment.method, reference=body.payment.reference, recorded_by=user.id)
        db.add(pay)
        pays.append(pay)
    await db.commit()
    return ser_bill(bill, pays, p.name)


@router.post("/bills/{bill_id}/payments")
async def add_payment(bill_id: str, body: PaymentBody, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    bill = await get_or_404(db, Bill, bill_id, "bill")
    db.add(Payment(bill_id=bill.id, patient_id=bill.patient_id, amount=body.amount, method=body.method,
                   reference=body.reference, recorded_by=user.id))
    await db.commit()
    pays = (await bills_with_payments(db, [bill]))[bill.id]
    return ser_bill(bill, pays, (await db.get(Patient, bill.patient_id)).name)


class PaymentPatch(BaseModel):
    status: str


@router.patch("/payments/{payment_id}")
async def verify_payment(payment_id: str, body: PaymentPatch, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    pay = await get_or_404(db, Payment, payment_id, "payment")
    if body.status not in ("confirmed", "rejected"):
        raise HTTPException(400, "Unknown status")
    pay.status = body.status
    pay.recorded_by = user.id
    await db.commit()
    return {"ok": True}


async def upi_for_bill(db: AsyncSession, bill: Bill) -> dict:
    s = await clinic_settings(db)
    pays = (await bills_with_payments(db, [bill]))[bill.id]
    due = max(0, bill.total - sum(p.amount for p in pays if p.status == "confirmed"))
    if not s.get("upi_vpa"):
        return {"configured": False, "due": due}
    uri = upi_uri(s["upi_vpa"], s.get("upi_name") or s["clinic_name"], due, f"Bill {str(bill.id)[:8]}")
    return {"configured": True, "due": due, "uri": uri, "svg": qr_svg(uri), "payee": s.get("upi_name") or s["clinic_name"]}


@router.get("/bills/{bill_id}/upi")
async def bill_upi(bill_id: str, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    return await upi_for_bill(db, await get_or_404(db, Bill, bill_id, "bill"))


@router.delete("/bills/{bill_id}")
async def delete_bill(bill_id: str, user: User = Depends(require_doctor), db: AsyncSession = Depends(get_db)):
    bill = await get_or_404(db, Bill, bill_id, "bill")
    await db.delete(bill)
    await db.commit()
    return {"ok": True}


# ---------- Lab work ----------

class LabBody(BaseModel):
    patient_id: uuid.UUID
    work: str = Field(min_length=1, max_length=80)
    lab_name: str = Field(default="", max_length=120)
    teeth: list[int] = []
    shade: str | None = Field(default=None, max_length=20)
    sent_on: date | None = None
    due_on: date | None = None
    notes: str | None = Field(default=None, max_length=1000)


class LabPatch(BaseModel):
    work: str | None = Field(default=None, max_length=80)
    lab_name: str | None = Field(default=None, max_length=120)
    teeth: list[int] | None = None
    shade: str | None = Field(default=None, max_length=20)
    sent_on: date | None = None
    due_on: date | None = None
    status: str | None = None
    notes: str | None = Field(default=None, max_length=1000)


@router.get("/lab")
async def list_lab(user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(
        select(LabCase, Patient.name).join(Patient, Patient.id == LabCase.patient_id)
        .order_by(LabCase.due_on.asc().nulls_last(), LabCase.created_at.desc()).limit(300)
    )).all()
    return [ser_lab(c, name) for c, name in rows]


@router.post("/lab")
async def create_lab(body: LabBody, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    p = await get_or_404(db, Patient, body.patient_id, "patient")
    c = LabCase(patient_id=p.id, work=body.work, lab_name=body.lab_name, teeth=parse_teeth(body.teeth),
                shade=body.shade, sent_on=body.sent_on or config.clinic_today(),
                due_on=body.due_on or config.clinic_today() + timedelta(days=7), notes=body.notes)
    db.add(c)
    await db.commit()
    return ser_lab(c, p.name)


@router.patch("/lab/{case_id}")
async def update_lab(case_id: str, body: LabPatch, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    c = await get_or_404(db, LabCase, case_id, "lab case")
    data = body.model_dump(exclude_unset=True)
    if "status" in data and data["status"] not in LAB_STATUSES:
        raise HTTPException(400, "Unknown status")
    if "teeth" in data:
        data["teeth"] = parse_teeth(data["teeth"])
    for key, value in data.items():
        setattr(c, key, value)
    await db.commit()
    return ser_lab(c, (await db.get(Patient, c.patient_id)).name)


@router.delete("/lab/{case_id}")
async def delete_lab(case_id: str, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    c = await get_or_404(db, LabCase, case_id, "lab case")
    await db.delete(c)
    await db.commit()
    return {"ok": True}


@router.get("/lab/{case_id}/message")
async def lab_message(case_id: str, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    c = await get_or_404(db, LabCase, case_id, "lab case")
    p = await db.get(Patient, c.patient_id)
    s = await clinic_settings(db)
    teeth = ", ".join(str(t) for t in c.teeth or []) or "-"
    text = (f"{s['clinic_name']}: {c.work} for {p.name}. Teeth {teeth}."
            f"{' Shade ' + c.shade + '.' if c.shade else ''}"
            f"{' Needed by ' + c.due_on.strftime('%d %b') + '.' if c.due_on else ''}"
            f"{' Notes: ' + c.notes if c.notes else ''}")
    return {"text": text, "whatsapp_url": whatsapp_url(None, text)}


# ---------- Morning huddle ----------

@router.get("/huddle")
async def huddle(day: date | None = None, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    day = day or config.clinic_today()
    start, end = _day_bounds(day)
    rows = (await db.execute(
        select(Appointment, Patient).join(Patient, Patient.id == Appointment.patient_id)
        .where(Appointment.starts_at >= start, Appointment.starts_at < end).order_by(Appointment.starts_at)
    )).all()
    ids = [p.id for _, p in rows]
    dues = await balances(db, ids)
    last: dict = {}
    if ids:
        visits = (await db.execute(
            select(Visit).where(Visit.patient_id.in_(ids)).order_by(Visit.visit_date.desc(), Visit.created_at.desc())
        )).scalars().all()
        for v in visits:
            last.setdefault(v.patient_id, v)
    appts = []
    for a, p in rows:
        item = ser_appt(a, p)
        lv = last.get(p.id)
        item["balance"] = dues.get(p.id, 0)
        item["last_visit"] = {"date": lv.visit_date.isoformat(), "text": visit_text(lv)[:220]} if lv else None
        appts.append(item)
    labs = (await db.execute(
        select(LabCase, Patient.name).join(Patient, Patient.id == LabCase.patient_id)
        .where(LabCase.status == "sent", LabCase.due_on <= day + timedelta(days=1)).order_by(LabCase.due_on)
    )).all()
    since = datetime.now(timezone.utc) - timedelta(days=3)
    uploads = (await db.execute(
        select(Document, Patient.name).join(Patient, Patient.id == Document.patient_id)
        .where(Document.uploaded_via == "patient", Document.created_at >= since).order_by(Document.created_at.desc()).limit(20)
    )).all()
    collected = await db.scalar(select(func.coalesce(func.sum(Payment.amount), 0)).where(
        Payment.status == "confirmed", Payment.received_at >= start, Payment.received_at < end))
    claimed = await db.scalar(select(func.count()).select_from(Payment).where(Payment.status == "claimed"))
    drafts = await db.scalar(select(func.count()).select_from(VoiceDraft))
    reviews = await db.scalar(select(func.count()).select_from(ImportJob).where(ImportJob.status.in_(["queued", "processing", "review"])))
    requests = await db.scalar(select(func.count()).select_from(Appointment).where(Appointment.status == "requested"))
    return {
        "date": day.isoformat(),
        "appointments": appts,
        "lab_due": [ser_lab(c, name) for c, name in labs],
        "patient_uploads": [{**ser_document(d), "patient_name": name} for d, name in uploads],
        "stats": {
            "appointments": len(appts),
            "done": sum(1 for a in appts if a["status"] == "done"),
            "collected_today": int(collected or 0),
            "payments_to_verify": int(claimed or 0),
            "drafts": int(drafts or 0),
            "imports_to_review": int(reviews or 0),
            "appointment_requests": int(requests or 0),
        },
    }


# ---------- Settings and team ----------

class SettingsBody(BaseModel):
    clinic_name: str | None = Field(default=None, max_length=120)
    doctor_name: str | None = Field(default=None, max_length=120)
    clinic_phone: str | None = Field(default=None, max_length=20)
    clinic_address: str | None = Field(default=None, max_length=300)
    upi_vpa: str | None = Field(default=None, max_length=80, pattern=r"^$|^[a-zA-Z0-9._-]{2,64}@[a-zA-Z]{2,64}$")
    upi_name: str | None = Field(default=None, max_length=80)


@router.get("/settings")
async def get_settings(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    return await clinic_settings(db)


@router.put("/settings")
async def put_settings(body: SettingsBody, user: User = Depends(require_doctor), db: AsyncSession = Depends(get_db)):
    current = await clinic_settings(db)
    current.update({k: v.strip() for k, v in body.model_dump(exclude_unset=True).items() if v is not None})
    await db.merge(Setting(key="clinic", value=current))
    await db.commit()
    return current


class StaffBody(BaseModel):
    role: str
    name: str = Field(min_length=1, max_length=120)
    username: str = Field(min_length=3, max_length=120)
    password: str


class StaffPatch(BaseModel):
    is_active: bool | None = None
    password: str | None = None
    name: str | None = Field(default=None, max_length=120)


def ser_staff(u: User) -> dict:
    return {"id": str(u.id), "role": u.role, "name": u.name, "username": u.username, "is_active": u.is_active,
            "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None}


@router.get("/admin/users")
async def list_staff(user: User = Depends(require_doctor), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(User).where(User.role.in_(["doctor", "receptionist"])).order_by(User.created_at))).scalars().all()
    return [ser_staff(u) for u in rows]


@router.post("/admin/users")
async def create_staff(body: StaffBody, user: User = Depends(require_doctor), db: AsyncSession = Depends(get_db)):
    if body.role not in ("doctor", "receptionist"):
        raise HTTPException(400, "Role must be doctor or receptionist")
    validate_password(body.password)
    username = normalize_username(body.username)
    if await db.scalar(select(User).where(User.username == username)):
        raise HTTPException(409, "That username is taken")
    u = User(role=body.role, name=body.name.strip(), username=username, password_hash=hash_password(body.password))
    db.add(u)
    await db.commit()
    return ser_staff(u)


@router.patch("/admin/users/{user_id}")
async def update_staff(user_id: str, body: StaffPatch, user: User = Depends(require_doctor), db: AsyncSession = Depends(get_db)):
    u = await get_or_404(db, User, user_id, "user")
    if u.role not in ("doctor", "receptionist"):
        raise HTTPException(400, "Manage patient accounts from the patient page")
    if body.is_active is not None:
        if u.id == user.id and not body.is_active:
            raise HTTPException(400, "You cannot deactivate yourself")
        u.is_active = body.is_active
    if body.password:
        validate_password(body.password)
        u.password_hash = hash_password(body.password)
    if body.name:
        u.name = body.name.strip()
    await db.commit()
    return ser_staff(u)
