"""Where the data lives, backups and the recovery kit. Doctor only."""
import base64
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

import backup
import config
import storage
from common import clinic_settings, qr_svg
from database import get_db
from models import User
from security import failed_logins, require_doctor, verify_password

router = APIRouter(prefix="/api/admin", tags=["data and backups"])


@router.get("/data")
async def data_status(user: User = Depends(require_doctor), db: AsyncSession = Depends(get_db)):
    try:
        places, problem = [t.describe() for t in backup.targets()], None
    except Exception as exc:
        places, problem = [], str(exc)[:200]
    try:
        where = storage.blobs().describe()
    except Exception as exc:
        where = f"not reachable: {str(exc)[:200]}"
    host = urlparse(config.DATABASE_URL).hostname or ""
    return {
        "storage": {"backend": config.STORAGE_BACKEND, "where": where},
        "database": "this computer" if host in ("", "localhost", "127.0.0.1", "::1") else host,
        "backup": {"places": places, "problem": problem, "every_hours": config.BACKUP_EVERY_HOURS,
                   "keep": config.BACKUP_KEEP, **(await backup.load_status(db))},
        "ai": {
            "provider": config.ai_provider(),
            "hosted_by_nvidia": "api.nvidia.com" in config.NVIDIA_BASE_URL,
            "text_model": config.NVIDIA_TEXT_MODEL,
            "vision_model": config.NVIDIA_VISION_MODEL,
            "speech_model": config.NVIDIA_ASR_FUNCTION,
        },
    }


@router.post("/backup")
async def backup_now(user: User = Depends(require_doctor)):
    try:
        return await backup.run_backup("manual")
    except backup.BackupError as exc:
        raise HTTPException(400, str(exc))
    except Exception as exc:
        raise HTTPException(500, f"Backup failed: {str(exc)[:200]}")


class KitBody(BaseModel):
    password: str = Field(min_length=1, max_length=200)


@router.post("/recovery-kit")
async def recovery_kit(body: KitBody, user: User = Depends(require_doctor), db: AsyncSession = Depends(get_db)):
    """The one thing a backup cannot hold is the key that opens it, so the doctor prints it and keeps it safe."""
    guard = f"kit:{user.id}"
    if failed_logins.blocked(guard):
        raise HTTPException(429, "Too many wrong passwords. Try again in 15 minutes.")
    if not verify_password(body.password, user.password_hash):
        failed_logins.hit(guard)
        raise HTTPException(403, "Wrong password")
    failed_logins.reset(guard)
    key = base64.b64encode(storage.master_key()).decode()
    s = await clinic_settings(db)
    return JSONResponse(
        {
            "clinic": s["clinic_name"],
            "key": key,
            "qr_svg": qr_svg(key),
            "storage": storage.blobs().describe(),
            "backup_places": [t.describe() for t in backup.targets()],
            "env_name": "CHATTY_MASTER_KEY",
        },
        headers={"Cache-Control": "no-store"},
    )
