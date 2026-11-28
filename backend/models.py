import uuid
from datetime import date, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from database import Base

EMBED_DIM = 384


def _id() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def _created() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


def _patient_fk(nullable: bool = False):
    return mapped_column(UUID(as_uuid=True), ForeignKey("patients.id"), index=True, nullable=nullable)


def _user_fk():
    return mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)


def _doc_fk():
    return mapped_column(UUID(as_uuid=True), ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)


class Patient(Base):
    __tablename__ = "patients"
    id: Mapped[uuid.UUID] = _id()
    name: Mapped[str] = mapped_column(String(160))
    phone: Mapped[str | None] = mapped_column(String(20), index=True)
    age: Mapped[int | None] = mapped_column(Integer)
    sex: Mapped[str | None] = mapped_column(String(10))
    language: Mapped[str] = mapped_column(String(8), default="en")
    address: Mapped[str | None] = mapped_column(Text)
    file_no: Mapped[str | None] = mapped_column(String(40), index=True)
    alerts: Mapped[list] = mapped_column(JSONB, default=list)
    medical_history: Mapped[dict] = mapped_column(JSONB, default=dict)
    notes: Mapped[str | None] = mapped_column(Text)
    archived: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = _id()
    role: Mapped[str] = mapped_column(String(20), index=True)
    name: Mapped[str] = mapped_column(String(120))
    username: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    password_hash: Mapped[str | None] = mapped_column(String(255))
    patient_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("patients.id"), unique=True, nullable=True
    )
    invite_hash: Mapped[str | None] = mapped_column(String(64))
    invite_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created()


class AuthSession(Base):
    __tablename__ = "auth_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created()


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[uuid.UUID] = _id()
    patient_id: Mapped[uuid.UUID | None] = _patient_fk(nullable=True)
    kind: Mapped[str] = mapped_column(String(20), index=True)
    subtype: Mapped[str | None] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(200), default="")
    teeth: Mapped[list[int]] = mapped_column(ARRAY(Integer), default=list)
    taken_on: Mapped[date | None] = mapped_column(Date)
    mime: Mapped[str] = mapped_column(String(100))
    filename: Mapped[str | None] = mapped_column(String(200))
    size_bytes: Mapped[int] = mapped_column(Integer)
    blob_key: Mapped[str] = mapped_column(String(64))
    thumb_key: Mapped[str | None] = mapped_column(String(64))
    visible_to_patient: Mapped[bool] = mapped_column(Boolean, default=False)
    uploaded_via: Mapped[str] = mapped_column(String(10), default="staff")
    uploaded_by: Mapped[uuid.UUID | None] = _user_fk()
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()


class Visit(Base):
    __tablename__ = "visits"
    id: Mapped[uuid.UUID] = _id()
    patient_id: Mapped[uuid.UUID] = _patient_fk()
    visit_date: Mapped[date] = mapped_column(Date, index=True)
    source: Mapped[str] = mapped_column(String(20), default="voice")
    transcript: Mapped[str | None] = mapped_column(Text)
    note: Mapped[dict] = mapped_column(JSONB, default=dict)
    teeth: Mapped[list[int]] = mapped_column(ARRAY(Integer), default=list)
    procedures: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    medications: Mapped[list] = mapped_column(JSONB, default=list)
    summary: Mapped[dict] = mapped_column(JSONB, default=dict)
    embedding = mapped_column(Vector(EMBED_DIM), nullable=True)
    document_id: Mapped[uuid.UUID | None] = _doc_fk()
    audio_document_id: Mapped[uuid.UUID | None] = _doc_fk()
    created_by: Mapped[uuid.UUID | None] = _user_fk()
    created_at: Mapped[datetime] = _created()


class Appointment(Base):
    __tablename__ = "appointments"
    id: Mapped[uuid.UUID] = _id()
    patient_id: Mapped[uuid.UUID] = _patient_fk()
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    duration_min: Mapped[int] = mapped_column(Integer, default=30)
    reason: Mapped[str] = mapped_column(String(200), default="")
    status: Mapped[str] = mapped_column(String(20), default="booked")
    notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = _user_fk()
    created_at: Mapped[datetime] = _created()


class Task(Base):
    __tablename__ = "tasks"
    id: Mapped[uuid.UUID] = _id()
    patient_id: Mapped[uuid.UUID] = _patient_fk()
    title: Mapped[str] = mapped_column(String(200))
    details: Mapped[str | None] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(20), default="upload")
    status: Mapped[str] = mapped_column(String(20), default="open", index=True)
    due_on: Mapped[date | None] = mapped_column(Date)
    document_id: Mapped[uuid.UUID | None] = _doc_fk()
    created_by: Mapped[uuid.UUID | None] = _user_fk()
    created_at: Mapped[datetime] = _created()
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Bill(Base):
    __tablename__ = "bills"
    id: Mapped[uuid.UUID] = _id()
    patient_id: Mapped[uuid.UUID] = _patient_fk()
    items: Mapped[list] = mapped_column(JSONB, default=list)
    total: Mapped[int] = mapped_column(Integer, default=0)
    notes: Mapped[str | None] = mapped_column(Text)
    visit_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("visits.id", ondelete="SET NULL"), nullable=True
    )
    created_by: Mapped[uuid.UUID | None] = _user_fk()
    created_at: Mapped[datetime] = _created()


class Payment(Base):
    __tablename__ = "payments"
    id: Mapped[uuid.UUID] = _id()
    bill_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("bills.id", ondelete="CASCADE"), index=True
    )
    patient_id: Mapped[uuid.UUID] = _patient_fk()
    amount: Mapped[int] = mapped_column(Integer)
    method: Mapped[str] = mapped_column(String(20), default="cash")
    reference: Mapped[str | None] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(20), default="confirmed")
    recorded_by: Mapped[uuid.UUID | None] = _user_fk()
    received_at: Mapped[datetime] = _created()


class LabCase(Base):
    __tablename__ = "lab_cases"
    id: Mapped[uuid.UUID] = _id()
    patient_id: Mapped[uuid.UUID] = _patient_fk()
    lab_name: Mapped[str] = mapped_column(String(120), default="")
    work: Mapped[str] = mapped_column(String(80))
    teeth: Mapped[list[int]] = mapped_column(ARRAY(Integer), default=list)
    shade: Mapped[str | None] = mapped_column(String(20))
    sent_on: Mapped[date | None] = mapped_column(Date)
    due_on: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="sent", index=True)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()


class Prescription(Base):
    __tablename__ = "prescriptions"
    id: Mapped[uuid.UUID] = _id()
    patient_id: Mapped[uuid.UUID] = _patient_fk()
    visit_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("visits.id", ondelete="SET NULL"), nullable=True
    )
    items: Mapped[list] = mapped_column(JSONB, default=list)
    advice: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = _user_fk()
    created_at: Mapped[datetime] = _created()


class VoiceDraft(Base):
    __tablename__ = "voice_drafts"
    id: Mapped[uuid.UUID] = _id()
    status: Mapped[str] = mapped_column(String(20), default="ready", index=True)
    transcript: Mapped[str] = mapped_column(Text, default="")
    intent: Mapped[str] = mapped_column(String(20), default="note")
    patient_id: Mapped[uuid.UUID | None] = _patient_fk(nullable=True)
    heard_name: Mapped[str | None] = mapped_column(String(160))
    candidates: Mapped[list] = mapped_column(JSONB, default=list)
    data: Mapped[dict] = mapped_column(JSONB, default=dict)
    answer: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str | None] = mapped_column(String(8))
    audio_document_id: Mapped[uuid.UUID | None] = _doc_fk()
    error: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = _user_fk()
    created_at: Mapped[datetime] = _created()


class ImportJob(Base):
    __tablename__ = "import_jobs"
    id: Mapped[uuid.UUID] = _id()
    document_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("documents.id"))
    status: Mapped[str] = mapped_column(String(20), default="queued", index=True)
    result: Mapped[dict] = mapped_column(JSONB, default=dict)
    candidates: Mapped[list] = mapped_column(JSONB, default=list)
    patient_id: Mapped[uuid.UUID | None] = _patient_fk(nullable=True)
    error: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = _user_fk()
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class ScanJob(Base):
    __tablename__ = "scan_jobs"
    id: Mapped[uuid.UUID] = _id()
    kind: Mapped[str] = mapped_column(String(20), default="video")
    patient_id: Mapped[uuid.UUID | None] = _patient_fk(nullable=True)
    arch: Mapped[str | None] = mapped_column(String(10))
    board: Mapped[dict] = mapped_column(JSONB, default=dict)
    video_document_id: Mapped[uuid.UUID | None] = _doc_fk()
    model_document_id: Mapped[uuid.UUID | None] = _doc_fk()
    status: Mapped[str] = mapped_column(String(20), default="queued", index=True)
    metrics: Mapped[dict] = mapped_column(JSONB, default=dict)
    error: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = _user_fk()
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class ShadeRef(Base):
    __tablename__ = "shade_refs"
    id: Mapped[uuid.UUID] = _id()
    shade: Mapped[str] = mapped_column(String(20))
    L: Mapped[float] = mapped_column(Float)
    a: Mapped[float] = mapped_column(Float)
    b: Mapped[float] = mapped_column(Float)
    created_by: Mapped[uuid.UUID | None] = _user_fk()
    created_at: Mapped[datetime] = _created()


class ShadeReading(Base):
    __tablename__ = "shade_readings"
    id: Mapped[uuid.UUID] = _id()
    patient_id: Mapped[uuid.UUID | None] = _patient_fk(nullable=True)
    tooth: Mapped[int | None] = mapped_column(Integer)
    L: Mapped[float] = mapped_column(Float)
    a: Mapped[float] = mapped_column(Float)
    b: Mapped[float] = mapped_column(Float)
    matches: Mapped[list] = mapped_column(JSONB, default=list)
    quality: Mapped[dict] = mapped_column(JSONB, default=dict)
    document_id: Mapped[uuid.UUID | None] = _doc_fk()
    created_by: Mapped[uuid.UUID | None] = _user_fk()
    created_at: Mapped[datetime] = _created()


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[dict] = mapped_column(JSONB, default=dict)
