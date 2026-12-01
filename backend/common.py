import uuid
from datetime import date, datetime
from urllib.parse import quote

from fastapi import HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

import config
import dental
import storage
from matching import PatientRef
from models import Bill, Document, LabCase, Patient, Payment, Setting, Task, User, Visit

DOCUMENT_KINDS = {"radiograph", "report", "photo", "handwritten", "diary", "prescription", "audio", "scan_video", "scan_model", "other"}
RADIOGRAPH_TYPES = ["IOPA", "Bitewing", "OPG", "Lateral Ceph", "CBCT", "Occlusal", "Other"]
SETTINGS_DEFAULTS = {
    "clinic_name": "Dr. Sandhya's Total Dental Care",
    "doctor_name": "Dr. Sandhya",
    "clinic_phone": "",
    "clinic_address": "",
    "upi_vpa": "",
    "upi_name": "",
}


def as_uuid(value: str | uuid.UUID | None, what: str = "item") -> uuid.UUID:
    if isinstance(value, uuid.UUID):
        return value
    try:
        return uuid.UUID(str(value))
    except (ValueError, TypeError):
        raise HTTPException(404, f"Unknown {what}")


async def get_or_404(db: AsyncSession, model, item_id, what: str):
    obj = await db.get(model, as_uuid(item_id, what))
    if obj is None:
        raise HTTPException(404, f"Unknown {what}")
    return obj


async def read_upload(file: UploadFile, max_mb: int) -> bytes:
    limit = max_mb * 1024 * 1024
    chunks, size = [], 0
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        size += len(chunk)
        if size > limit:
            raise HTTPException(413, f"File is larger than {max_mb} MB")
        chunks.append(chunk)
    data = b"".join(chunks)
    if not data:
        raise HTTPException(400, "The file is empty")
    return data


def parse_teeth(raw: str | list | None) -> list[int]:
    if raw is None:
        return []
    items = raw if isinstance(raw, list) else str(raw).replace(";", ",").split(",")
    out = []
    for item in items:
        try:
            t = int(str(item).strip())
        except ValueError:
            continue
        if t in dental.VALID_TEETH and t not in out:
            out.append(t)
    return out


def store_document(
    db: AsyncSession,
    data: bytes,
    mime: str,
    *,
    kind: str,
    patient_id: uuid.UUID | None,
    user: User | None,
    title: str = "",
    filename: str | None = None,
    subtype: str | None = None,
    teeth: list[int] | None = None,
    taken_on: date | None = None,
    visible_to_patient: bool = False,
    uploaded_via: str = "staff",
    notes: str | None = None,
) -> Document:
    thumb = storage.thumbnail(data, mime)
    doc = Document(
        id=uuid.uuid4(),
        patient_id=patient_id,
        kind=kind,
        subtype=subtype,
        title=title[:200],
        teeth=teeth or [],
        taken_on=taken_on,
        mime=mime,
        filename=(filename or "")[:200] or None,
        size_bytes=len(data),
        blob_key=storage.put(data),
        thumb_key=storage.put(thumb) if thumb else None,
        visible_to_patient=visible_to_patient,
        uploaded_via=uploaded_via,
        uploaded_by=user.id if user else None,
        notes=notes,
    )
    db.add(doc)
    return doc


def ser_document(d: Document) -> dict:
    return {
        "id": str(d.id),
        "patient_id": str(d.patient_id) if d.patient_id else None,
        "kind": d.kind,
        "subtype": d.subtype,
        "title": d.title,
        "teeth": d.teeth or [],
        "taken_on": d.taken_on.isoformat() if d.taken_on else None,
        "mime": d.mime,
        "size_bytes": d.size_bytes,
        "visible_to_patient": d.visible_to_patient,
        "uploaded_via": d.uploaded_via,
        "notes": d.notes,
        "created_at": d.created_at.isoformat() if d.created_at else None,
        "url": f"/api/documents/{d.id}/file",
        "thumb_url": f"/api/documents/{d.id}/thumb" if d.thumb_key else None,
    }


def ser_patient(p: Patient, extra: dict | None = None) -> dict:
    out = {
        "id": str(p.id),
        "name": p.name,
        "phone": p.phone,
        "age": p.age,
        "sex": p.sex,
        "language": p.language,
        "address": p.address,
        "file_no": p.file_no,
        "alerts": p.alerts or [],
        "medical_history": p.medical_history or {},
        "notes": p.notes,
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }
    out.update(extra or {})
    return out


def visit_text(v: Visit) -> str:
    note = v.note or {}
    parts = [note.get(k, "") for k in ("diary", "chief_complaint", "findings", "diagnosis", "treatment_done", "plan")]
    labels = [dental.PROCEDURE_LABELS.get(c, c) for c in v.procedures or []]
    text = " ".join(p for p in parts if isinstance(p, str) and p)
    if labels:
        text += " Procedures: " + ", ".join(labels) + "."
    if v.teeth:
        text += " Teeth: " + ", ".join(str(t) for t in v.teeth) + "."
    return text.strip() or (v.transcript or "")


def ser_visit(v: Visit, staff: bool = True) -> dict:
    out = {
        "id": str(v.id),
        "patient_id": str(v.patient_id),
        "visit_date": v.visit_date.isoformat(),
        "source": v.source,
        "teeth": v.teeth or [],
        "procedures": v.procedures or [],
        "medications": v.medications or [],
        "summary": v.summary or {},
        "created_at": v.created_at.isoformat() if v.created_at else None,
    }
    if staff:
        out.update({
            "transcript": v.transcript,
            "note": v.note or {},
            "document_id": str(v.document_id) if v.document_id else None,
            "audio_document_id": str(v.audio_document_id) if v.audio_document_id else None,
        })
    return out


def ser_task(t: Task, patient_name: str | None = None) -> dict:
    return {
        "id": str(t.id),
        "patient_id": str(t.patient_id),
        "patient_name": patient_name,
        "title": t.title,
        "details": t.details,
        "kind": t.kind,
        "status": t.status,
        "due_on": t.due_on.isoformat() if t.due_on else None,
        "document_id": str(t.document_id) if t.document_id else None,
        "created_at": t.created_at.isoformat() if t.created_at else None,
        "done_at": t.done_at.isoformat() if t.done_at else None,
    }


def ser_lab(c: LabCase, patient_name: str | None = None) -> dict:
    today = config.clinic_today()
    return {
        "id": str(c.id),
        "patient_id": str(c.patient_id),
        "patient_name": patient_name,
        "lab_name": c.lab_name,
        "work": c.work,
        "teeth": c.teeth or [],
        "shade": c.shade,
        "sent_on": c.sent_on.isoformat() if c.sent_on else None,
        "due_on": c.due_on.isoformat() if c.due_on else None,
        "status": c.status,
        "notes": c.notes,
        "overdue": bool(c.due_on and c.due_on < today and c.status == "sent"),
    }


def ser_bill(b: Bill, payments: list[Payment], patient_name: str | None = None) -> dict:
    paid = sum(p.amount for p in payments if p.status == "confirmed")
    claimed = sum(p.amount for p in payments if p.status == "claimed")
    due = max(0, b.total - paid)
    return {
        "id": str(b.id),
        "patient_id": str(b.patient_id),
        "patient_name": patient_name,
        "items": b.items or [],
        "total": b.total,
        "paid": paid,
        "claimed": claimed,
        "due": due,
        "status": "paid" if due == 0 else ("partial" if paid else "due"),
        "notes": b.notes,
        "created_at": b.created_at.isoformat() if b.created_at else None,
        "payments": [
            {
                "id": str(p.id),
                "amount": p.amount,
                "method": p.method,
                "reference": p.reference,
                "status": p.status,
                "received_at": p.received_at.isoformat() if p.received_at else None,
            }
            for p in sorted(payments, key=lambda p: p.received_at or datetime.min)
        ],
    }


async def bills_with_payments(db: AsyncSession, bills: list[Bill]) -> dict[uuid.UUID, list[Payment]]:
    if not bills:
        return {}
    rows = (await db.execute(select(Payment).where(Payment.bill_id.in_([b.id for b in bills])))).scalars().all()
    out: dict[uuid.UUID, list[Payment]] = {b.id: [] for b in bills}
    for p in rows:
        out[p.bill_id].append(p)
    return out


async def balances(db: AsyncSession, patient_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    if not patient_ids:
        return {}
    billed = dict((await db.execute(
        select(Bill.patient_id, func.coalesce(func.sum(Bill.total), 0)).where(Bill.patient_id.in_(patient_ids)).group_by(Bill.patient_id)
    )).all())
    paid = dict((await db.execute(
        select(Payment.patient_id, func.coalesce(func.sum(Payment.amount), 0))
        .where(Payment.patient_id.in_(patient_ids), Payment.status == "confirmed")
        .group_by(Payment.patient_id)
    )).all())
    return {pid: max(0, int(billed.get(pid, 0)) - int(paid.get(pid, 0))) for pid in patient_ids}


async def last_visits(db: AsyncSession, patient_ids: list[uuid.UUID]) -> dict[uuid.UUID, date]:
    if not patient_ids:
        return {}
    rows = await db.execute(
        select(Visit.patient_id, func.max(Visit.visit_date)).where(Visit.patient_id.in_(patient_ids)).group_by(Visit.patient_id)
    )
    return dict(rows.all())


async def patient_refs(db: AsyncSession) -> list[PatientRef]:
    rows = await db.execute(select(Patient.id, Patient.name, Patient.phone, Patient.file_no).where(Patient.archived.is_(False)))
    return [PatientRef(r[0], r[1], r[2], r[3]) for r in rows.all()]


async def clinic_settings(db: AsyncSession) -> dict:
    row = await db.get(Setting, "clinic")
    return {**SETTINGS_DEFAULTS, **(row.value if row else {})}


def merge_alerts(existing: list, new: list) -> list:
    out = list(existing or [])
    seen = {a.get("label", "").strip().lower() for a in out}
    for a in new or []:
        label = (a.get("label") or "").strip()
        if label and label.lower() not in seen:
            seen.add(label.lower())
            out.append({"label": label, "severity": a.get("severity", "medium")})
    return out


def whatsapp_url(phone: str | None, text: str) -> str:
    digits = "".join(ch for ch in (phone or "") if ch.isdigit())
    if len(digits) == 10:
        digits = "91" + digits
    base = f"https://wa.me/{digits}" if digits else "https://wa.me/"
    return f"{base}?text={quote(text)}"


def upi_uri(vpa: str, name: str, amount: int, note: str) -> str:
    return f"upi://pay?pa={quote(vpa, safe='@.')}&pn={quote(name)}&am={amount:.2f}&cu=INR&tn={quote(note[:60])}"


def qr_svg(data: str) -> str:
    import io

    import qrcode
    import qrcode.image.svg

    img = qrcode.make(data, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=2)
    buf = io.BytesIO()
    img.save(buf)
    return buf.getvalue().decode()


def first_name(name: str) -> str:
    parts = [p for p in (name or "").split() if p.lower().rstrip(".") not in ("mr", "mrs", "ms", "dr", "smt", "shri", "baby", "master")]
    return parts[0] if parts else (name or "")
