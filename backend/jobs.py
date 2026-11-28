"""Background work: reading handwritten pages and building 3D scans, off the request path."""
import asyncio
import os
import tempfile
import uuid
from datetime import datetime, timezone

from sqlalchemy import select, update

import ai_adapter
import storage
from common import patient_refs, store_document
from database import SessionLocal
from matching import confident_pick, find_candidates
from models import Document, ImportJob, ScanJob
from scan3d import BoardSpec, reconstruct_video
from scan3d import benchmark as scan_benchmark
from scan3d.ply import model_ply

progress: dict[str, float] = {}
_import_wake = asyncio.Event()
_scan_wake = asyncio.Event()


def kick_imports() -> None:
    _import_wake.set()


def kick_scans() -> None:
    _scan_wake.set()


async def recover() -> None:
    async with SessionLocal() as db:
        await db.execute(update(ImportJob).where(ImportJob.status == "processing").values(status="queued"))
        await db.execute(update(ScanJob).where(ScanJob.status == "processing").values(status="queued"))
        await db.commit()


async def process_import(job_id: uuid.UUID) -> None:
    async with SessionLocal() as db:
        job = await db.get(ImportJob, job_id)
        doc = await db.get(Document, job.document_id)
        job.status = "processing"
        await db.commit()
        try:
            result = await ai_adapter.read_handwritten(storage.get(doc.blob_key))
            name = result["patient"]["name"]
            refs = await patient_refs(db)
            phone = result["patient"].get("phone") or ""
            candidates = find_candidates(name or None, f"{name} {phone}", refs)
            job.result = result
            job.candidates = candidates
            picked = confident_pick(candidates)
            job.patient_id = uuid.UUID(picked) if picked else doc.patient_id
            job.status = "review"
            job.error = None
        except ai_adapter.AIUnavailable as exc:
            job.result = {"patient": {}, "entries": [], "raw_text": "", "manual": True}
            job.patient_id = doc.patient_id
            job.status = "review"
            job.error = str(exc)
        except Exception as exc:
            job.status = "failed"
            job.error = str(exc)[:500]
        await db.commit()


async def import_worker() -> None:
    while True:
        try:
            async with SessionLocal() as db:
                ids = (await db.execute(
                    select(ImportJob.id).where(ImportJob.status == "queued").order_by(ImportJob.created_at).limit(10)
                )).scalars().all()
            for job_id in ids:
                await process_import(job_id)
            if not ids:
                _import_wake.clear()
                try:
                    await asyncio.wait_for(_import_wake.wait(), timeout=15)
                except TimeoutError:
                    pass
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(f"Import worker error: {exc}")
            await asyncio.sleep(5)


def _reconstruct_video_bytes(data: bytes, board: dict, on_progress) -> tuple[bytes, dict]:
    fd, path = tempfile.mkstemp(suffix=".mp4")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        res = reconstruct_video(path, BoardSpec.from_dict(board), progress=on_progress)
    finally:
        os.unlink(path)
    return model_ply(res.points, res.colors), {"stats": res.stats}


def _run_benchmark(preset: str, on_progress) -> tuple[bytes, dict]:
    res = scan_benchmark.run(preset=preset, progress=on_progress)
    ply = model_ply(res["points"], res["colors"], res["center"])
    return ply, {k: res[k] for k in ("conditions", "metrics", "stats", "seconds")}


async def process_scan(job_id: uuid.UUID) -> None:
    key = str(job_id)
    progress[key] = 0.0

    def on_progress(p: float) -> None:
        progress[key] = round(float(p), 3)

    async with SessionLocal() as db:
        job = await db.get(ScanJob, job_id)
        job.status = "processing"
        await db.commit()
        try:
            if job.kind == "benchmark":
                ply, metrics = await asyncio.to_thread(_run_benchmark, job.board.get("preset", "quick"), on_progress)
                title = "Accuracy benchmark (synthetic arch)"
            else:
                video = await db.get(Document, job.video_document_id)
                data = storage.get(video.blob_key)
                ply, metrics = await asyncio.to_thread(_reconstruct_video_bytes, data, job.board, on_progress)
                title = f"3D scan ({job.arch or 'arch'})"
            model = store_document(
                db, ply, "application/ply", kind="scan_model", patient_id=job.patient_id, user=None,
                title=title, filename="scan.ply",
            )
            await db.flush()
            job.model_document_id = model.id
            job.metrics = metrics
            job.status = "done"
            job.error = None
        except Exception as exc:
            job.status = "failed"
            job.error = str(exc)[:500]
        job.updated_at = datetime.now(timezone.utc)
        await db.commit()
    progress.pop(key, None)


async def scan_worker() -> None:
    while True:
        try:
            async with SessionLocal() as db:
                ids = (await db.execute(
                    select(ScanJob.id).where(ScanJob.status == "queued").order_by(ScanJob.created_at).limit(3)
                )).scalars().all()
            for job_id in ids:
                await process_scan(job_id)
            if not ids:
                _scan_wake.clear()
                try:
                    await asyncio.wait_for(_scan_wake.wait(), timeout=20)
                except TimeoutError:
                    pass
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(f"Scan worker error: {exc}")
            await asyncio.sleep(5)
