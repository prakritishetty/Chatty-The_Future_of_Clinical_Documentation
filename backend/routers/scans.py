import asyncio
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import config
import jobs
import shade
import storage
from common import as_uuid, get_or_404, read_upload, store_document
from database import get_db
from models import Patient, ScanJob, ShadeReading, ShadeRef, User
from scan3d import BoardSpec, error_budget, printable_png
from scan3d.budget import as_table, required_f_px
from security import require_doctor, require_staff

router = APIRouter(prefix="/api", tags=["3D scan and shade"])


def ser_scan(j: ScanJob) -> dict:
    return {
        "id": str(j.id),
        "kind": j.kind,
        "patient_id": str(j.patient_id) if j.patient_id else None,
        "arch": j.arch,
        "board": j.board or {},
        "status": j.status,
        "progress": jobs.progress.get(str(j.id), 1.0 if j.status == "done" else 0.0),
        "metrics": j.metrics or {},
        "error": j.error,
        "model_url": f"/api/documents/{j.model_document_id}/file" if j.model_document_id else None,
        "created_at": j.created_at.isoformat() if j.created_at else None,
    }


@router.get("/scans/marker.png")
async def marker(square_mm: float = Query(7.0, ge=3.0, le=15.0), user: User = Depends(require_staff)):
    png = await asyncio.to_thread(printable_png, BoardSpec(square_mm=square_mm))
    return Response(png, media_type="image/png", headers={"Content-Disposition": 'inline; filename="chatty-scan-marker.png"'})


@router.get("/scans/budget")
async def budget(
    f_px: float = Query(1400, gt=100, lt=20000), distance_mm: float = Query(100, gt=10, lt=1000),
    baseline_mm: float = Query(15, gt=0.5, lt=500), views: int = Query(4, ge=2, le=50),
    target_um: float = Query(50, gt=1, lt=2000), user: User = Depends(require_staff),
):
    b = error_budget(f_px=f_px, z_mm=distance_mm, baseline_mm=baseline_mm, n_views=views)
    return {"budget": b, "table": as_table(b), "f_px_for_target": round(required_f_px(target_um, distance_mm, baseline_mm, views), 0)}


@router.post("/scans")
async def upload_scan(
    video: UploadFile = File(...),
    patient_id: str | None = Form(None),
    arch: str = Form("lower"),
    square_mm: float = Form(7.0),
    user: User = Depends(require_staff),
    db: AsyncSession = Depends(get_db),
):
    if arch not in ("upper", "lower", "model"):
        raise HTTPException(400, "Arch must be upper, lower or model")
    if not 3.0 <= square_mm <= 15.0:
        raise HTTPException(400, "Marker square size looks wrong")
    pid = as_uuid(patient_id, "patient") if patient_id else None
    if pid and not await db.get(Patient, pid):
        raise HTTPException(404, "Unknown patient")
    data = await read_upload(video, config.MAX_VIDEO_MB)
    mime = storage.sniff_mime(data, video.content_type, video.filename)
    if mime not in ("video/mp4", "video/quicktime", "video/webm"):
        raise HTTPException(415, "Upload an MP4, MOV or WebM video")
    doc = store_document(db, data, mime, kind="scan_video", patient_id=pid, user=user,
                         title=f"Scan video ({arch})", filename=video.filename)
    await db.flush()
    job = ScanJob(kind="video", patient_id=pid, arch=arch, board=BoardSpec(square_mm=square_mm).as_dict(),
                  video_document_id=doc.id, created_by=user.id)
    db.add(job)
    await db.commit()
    jobs.kick_scans()
    return ser_scan(job)


class BenchmarkBody(BaseModel):
    preset: str = "quick"


@router.post("/scans/benchmark")
async def start_benchmark(body: BenchmarkBody, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    if body.preset not in ("quick", "standard"):
        raise HTTPException(400, "Preset must be quick or standard")
    job = ScanJob(kind="benchmark", board={"preset": body.preset}, created_by=user.id)
    db.add(job)
    await db.commit()
    jobs.kick_scans()
    return ser_scan(job)


@router.get("/scans")
async def list_scans(patient_id: str | None = None, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    stmt = select(ScanJob)
    if patient_id:
        stmt = stmt.where(ScanJob.patient_id == as_uuid(patient_id, "patient"))
    rows = (await db.execute(stmt.order_by(ScanJob.created_at.desc()).limit(50))).scalars().all()
    return [ser_scan(j) for j in rows]


@router.get("/scans/{job_id}")
async def get_scan(job_id: str, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    return ser_scan(await get_or_404(db, ScanJob, job_id, "scan"))


# ---------- Shade ----------

def _box(raw: str) -> list[float]:
    try:
        vals = [float(v) for v in raw.split(",")]
    except ValueError:
        raise HTTPException(400, "Boxes are four numbers: x0,y0,x1,y1")
    if len(vals) != 4 or not all(0 <= v <= 1 for v in vals):
        raise HTTPException(400, "Boxes are four numbers between 0 and 1")
    return vals


async def _measure(file: UploadFile, tooth_box: str, gray_box: str, gray_L: float) -> tuple[bytes, str, dict]:
    data = await read_upload(file, config.MAX_UPLOAD_MB)
    mime = storage.sniff_mime(data, file.content_type, file.filename)
    if mime not in ("image/jpeg", "image/png", "image/webp"):
        raise HTTPException(415, "Upload a JPG, PNG or WebP photo")
    try:
        rgb = await asyncio.to_thread(shade.load_rgb, data)
        result = shade.measure(rgb, _box(tooth_box), _box(gray_box), gray_L)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return data, mime, result


@router.get("/shade/refs")
async def list_refs(user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(ShadeRef).order_by(ShadeRef.shade))).scalars().all()
    return [{"id": str(r.id), "shade": r.shade, "lab": {"L": r.L, "a": r.a, "b": r.b}} for r in rows]


@router.post("/shade/refs")
async def add_ref(
    file: UploadFile = File(...),
    shade_name: str = Form(..., max_length=20),
    tooth_box: str = Form(...),
    gray_box: str = Form(...),
    gray_L: float = Form(50.0),
    user: User = Depends(require_doctor),
    db: AsyncSession = Depends(get_db),
):
    _, _, result = await _measure(file, tooth_box, gray_box, gray_L)
    lab = result["lab"]
    name = shade_name.strip().upper()
    existing = await db.scalar(select(ShadeRef).where(ShadeRef.shade == name))
    if existing:
        existing.L, existing.a, existing.b = lab["L"], lab["a"], lab["b"]
    else:
        db.add(ShadeRef(shade=name, L=lab["L"], a=lab["a"], b=lab["b"], created_by=user.id))
    await db.commit()
    return {"shade": name, **result}


@router.delete("/shade/refs/{ref_id}")
async def delete_ref(ref_id: str, user: User = Depends(require_doctor), db: AsyncSession = Depends(get_db)):
    ref = await get_or_404(db, ShadeRef, ref_id, "shade reference")
    await db.delete(ref)
    await db.commit()
    return {"ok": True}


@router.post("/shade/measure")
async def measure_shade(
    file: UploadFile = File(...),
    tooth_box: str = Form(...),
    gray_box: str = Form(...),
    gray_L: float = Form(50.0),
    patient_id: str | None = Form(None),
    tooth: int | None = Form(None),
    user: User = Depends(require_staff),
    db: AsyncSession = Depends(get_db),
):
    data, mime, result = await _measure(file, tooth_box, gray_box, gray_L)
    refs = (await db.execute(select(ShadeRef))).scalars().all()
    matches = shade.rank_shades(result["lab"], [{"shade": r.shade, "L": r.L, "a": r.a, "b": r.b} for r in refs])
    out = {**result, "matches": matches, "calibrated": bool(refs)}
    if patient_id:
        pid = as_uuid(patient_id, "patient")
        await get_or_404(db, Patient, pid, "patient")
        doc = store_document(db, data, mime, kind="photo", patient_id=pid, user=user, title="Shade photo",
                             teeth=[tooth] if tooth else [])
        await db.flush()
        reading = ShadeReading(id=uuid.uuid4(), patient_id=pid, tooth=tooth, L=result["lab"]["L"], a=result["lab"]["a"],
                               b=result["lab"]["b"], matches=matches, quality=result["quality"], document_id=doc.id,
                               created_by=user.id)
        db.add(reading)
        await db.commit()
        out["reading_id"] = str(reading.id)
    return out


class ShadeBody(BaseModel):
    L: float = Field(ge=0, le=100)
    a: float = Field(ge=-128, le=128)
    b: float = Field(ge=-128, le=128)


@router.post("/shade/match")
async def match_lab(body: ShadeBody, user: User = Depends(require_staff), db: AsyncSession = Depends(get_db)):
    refs = (await db.execute(select(ShadeRef))).scalars().all()
    return shade.rank_shades(body.model_dump(), [{"shade": r.shade, "L": r.L, "a": r.a, "b": r.b} for r in refs])
