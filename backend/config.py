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

# NVIDIA NIM. The same settings work for NVIDIA's hosted API and for self-hosted NIM containers.
NVIDIA_BASE_URL = os.getenv("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1").rstrip("/")
NVIDIA_TEXT_MODEL = os.getenv("NVIDIA_TEXT_MODEL", "nvidia/nemotron-3.5-super-vl-120b-a12b")
NVIDIA_VISION_MODEL = os.getenv("NVIDIA_VISION_MODEL", "nvidia/nemotron-3.5-super-vl-120b-a12b")
NVIDIA_SPEECH_MODEL = os.getenv("NVIDIA_SPEECH_MODEL", "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning")
NVIDIA_ASR_SERVER = os.getenv("NVIDIA_ASR_SERVER", "grpc.nvcf.nvidia.com:443")
NVIDIA_ASR_FUNCTION = os.getenv("NVIDIA_ASR_FUNCTION", "whisper-large-v3")
NVIDIA_ASR_FUNCTION_ID = os.getenv("NVIDIA_ASR_FUNCTION_ID", "")
NVIDIA_FUNCTIONS_URL = os.getenv("NVIDIA_FUNCTIONS_URL", "https://api.nvcf.nvidia.com/v2/nvcf/functions")

# Where encrypted files live: "local" (STORAGE_DIR) or "s3" (any S3-compatible bucket: AWS, Cloudflare R2, Backblaze B2, MinIO).
STORAGE_BACKEND = os.getenv("STORAGE_BACKEND", "local").strip().lower()
S3_BUCKET = os.getenv("S3_BUCKET", "")
S3_ENDPOINT_URL = os.getenv("S3_ENDPOINT_URL", "") or None
S3_REGION = os.getenv("S3_REGION", "") or None
S3_PREFIX = os.getenv("S3_PREFIX", "chatty/")

# Encrypted backups of the database (and, for local storage, of the files) go to a second place.
BACKUP_DIR = os.getenv("BACKUP_DIR", "")
BACKUP_KEEP = int(os.getenv("BACKUP_KEEP", "30"))
BACKUP_EVERY_HOURS = float(os.getenv("BACKUP_EVERY_HOURS", "24"))

CLINIC_TZ = ZoneInfo(os.getenv("CLINIC_TIMEZONE", "Asia/Kolkata"))


def ai_provider() -> str:
    """'nvidia' when a key is configured (or forced), otherwise the offline rules engine."""
    forced = os.getenv("AI_PROVIDER", "auto").lower()
    if forced in ("nvidia", "rules"):
        return forced
    return "nvidia" if os.getenv("NVIDIA_API_KEY") else "rules"


def clinic_now() -> datetime:
    return datetime.now(CLINIC_TZ)


def clinic_today() -> date:
    return clinic_now().date()
