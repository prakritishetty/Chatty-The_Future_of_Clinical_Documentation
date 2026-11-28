import os
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


DATABASE_URL = os.getenv("DATABASE_URL", "")
ADMIN_DATABASE_URL = os.getenv("ADMIN_DATABASE_URL", "")
STORAGE_DIR = Path(os.getenv("STORAGE_DIR", str(BASE_DIR / "storage")))
ALLOWED_ORIGINS = [
    o.strip()
    for o in os.getenv("ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
    if o.strip()
]
COOKIE_SECURE = _bool("COOKIE_SECURE", False)
SESSION_DAYS = int(os.getenv("SESSION_DAYS", "14"))
RUN_WORKERS = _bool("RUN_WORKERS", True)
EMBEDDINGS = os.getenv("EMBEDDINGS", "fastembed").lower()
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "40"))
MAX_VIDEO_MB = int(os.getenv("MAX_VIDEO_MB", "400"))
FRONTEND_DIST = BASE_DIR.parent / "frontend" / "dist"

GROQ_WHISPER_MODEL = os.getenv("GROQ_WHISPER_MODEL", "whisper-large-v3")
GROQ_TEXT_MODEL = os.getenv("GROQ_TEXT_MODEL", "llama-3.3-70b-versatile")
GROQ_VISION_MODEL = os.getenv("GROQ_VISION_MODEL", "meta-llama/llama-4-scout-17b-16e-instruct")

CLINIC_TZ = ZoneInfo(os.getenv("CLINIC_TIMEZONE", "Asia/Kolkata"))


def ai_provider() -> str:
    """'groq' when a key is configured (or forced), otherwise the offline rules engine."""
    forced = os.getenv("AI_PROVIDER", "auto").lower()
    if forced in ("groq", "rules"):
        return forced
    return "groq" if os.getenv("GROQ_API_KEY") else "rules"


def clinic_now() -> datetime:
    return datetime.now(CLINIC_TZ)


def clinic_today() -> date:
    return clinic_now().date()
