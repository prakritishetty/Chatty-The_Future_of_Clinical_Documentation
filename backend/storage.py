import base64
import io
import os
import re
import uuid
from pathlib import Path
from urllib.parse import urlparse

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from PIL import Image, ImageOps

import config

MAGIC = b"CHV1"
THUMB_PX = 480

IMAGE_MIMES = {"image/jpeg", "image/png", "image/webp"}
AUDIO_MIMES = {"audio/webm", "audio/ogg", "audio/mp4", "audio/mpeg", "audio/wav"}
VIDEO_MIMES = {"video/mp4", "video/quicktime", "video/webm"}


class StorageError(Exception):
    pass


def master_key() -> bytes:
    raw = os.getenv("CHATTY_MASTER_KEY", "")
    if not raw:
        raise StorageError("CHATTY_MASTER_KEY is not set. Run `python init_db.py` once to create it.")
    key = base64.b64decode(raw)
    if len(key) != 32:
        raise StorageError("CHATTY_MASTER_KEY must be 32 bytes, base64-encoded")
    return key


def new_master_key() -> str:
    return base64.b64encode(AESGCM.generate_key(bit_length=256)).decode()


def check_key(blob_key: str) -> str:
    if not re.fullmatch(r"[0-9a-f]{32}", blob_key or ""):
        raise StorageError("Bad blob key")
    return blob_key


class LocalBlobs:
    """Sealed blobs in a folder on this computer."""

    name = "local"

    def __init__(self, root: Path):
        self.root = root

    def path(self, blob_key: str) -> Path:
        return self.root / blob_key[:2] / check_key(blob_key)

    def write(self, blob_key: str, sealed: bytes) -> None:
        path = self.path(blob_key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(sealed)

    def read(self, blob_key: str) -> bytes:
        return self.path(blob_key).read_bytes()

    def exists(self, blob_key: str) -> bool:
        return self.path(blob_key).exists()

    def delete(self, blob_key: str) -> None:
        self.path(blob_key).unlink(missing_ok=True)

    def keys(self):
        for path in self.root.glob("??/*"):
            if re.fullmatch(r"[0-9a-f]{32}", path.name):
                yield path.name

    def describe(self) -> str:
        return f"a folder on this computer ({self.root})"


class BucketBlobs:
    """Sealed blobs in any S3-compatible bucket. The bucket only ever sees encrypted bytes."""

    name = "s3"

    def __init__(self):
        import boto3

        if not config.S3_BUCKET:
            raise StorageError("STORAGE_BACKEND=s3 needs S3_BUCKET")
        self.bucket = config.S3_BUCKET
        self.client = boto3.client(
            "s3",
            endpoint_url=config.S3_ENDPOINT_URL,
            region_name=config.S3_REGION,
            aws_access_key_id=os.getenv("S3_ACCESS_KEY_ID") or None,
            aws_secret_access_key=os.getenv("S3_SECRET_ACCESS_KEY") or None,
        )

    def object_key(self, blob_key: str) -> str:
        return f"{config.S3_PREFIX}blobs/{blob_key[:2]}/{check_key(blob_key)}"

    def write(self, blob_key: str, sealed: bytes) -> None:
        self.client.put_object(Bucket=self.bucket, Key=self.object_key(blob_key), Body=sealed,
                               ContentType="application/octet-stream")

    def read(self, blob_key: str) -> bytes:
        return self.client.get_object(Bucket=self.bucket, Key=self.object_key(blob_key))["Body"].read()

    def exists(self, blob_key: str) -> bool:
        from botocore.exceptions import ClientError

        try:
            self.client.head_object(Bucket=self.bucket, Key=self.object_key(blob_key))
            return True
        except ClientError:
            return False

    def delete(self, blob_key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=self.object_key(blob_key))

    def describe(self) -> str:
        host = urlparse(config.S3_ENDPOINT_URL).hostname if config.S3_ENDPOINT_URL else "Amazon S3"
        return f"the bucket '{self.bucket}' at {host}, encrypted before upload"


_blobs: LocalBlobs | BucketBlobs | None = None


def blobs() -> LocalBlobs | BucketBlobs:
    global _blobs
    if _blobs is None:
        _blobs = BucketBlobs() if config.STORAGE_BACKEND == "s3" else LocalBlobs(config.STORAGE_DIR)
    return _blobs


def seal(data: bytes, aad: bytes) -> bytes:
    nonce = os.urandom(12)
    return MAGIC + nonce + AESGCM(master_key()).encrypt(nonce, data, aad)


def unseal(raw: bytes, aad: bytes) -> bytes:
    if raw[:4] != MAGIC:
        raise StorageError("Unknown blob format")
    return AESGCM(master_key()).decrypt(raw[4:16], raw[16:], aad)


def put(data: bytes) -> str:
    blob_key = uuid.uuid4().hex
    blobs().write(blob_key, seal(data, blob_key.encode()))
    return blob_key


def get(blob_key: str) -> bytes:
    return unseal(blobs().read(check_key(blob_key)), blob_key.encode())


def remove(blob_key: str | None) -> None:
    if not blob_key:
        return
    try:
        blobs().delete(blob_key)
    except StorageError:
        pass


def sniff_mime(data: bytes, declared: str | None, filename: str | None) -> str | None:
    """Trust the bytes, not the browser. Returns None for anything we do not accept."""
    head = data[:64]
    declared = (declared or "").split(";")[0].strip().lower()
    name = (filename or "").lower()
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return "audio/wav"
    if head.startswith(b"%PDF-"):
        return "application/pdf"
    if head.startswith(b"OggS"):
        return "audio/ogg"
    if head.startswith(b"ID3") or head[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
        return "audio/mpeg"
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        return "audio/webm" if declared.startswith("audio/") else "video/webm"
    if head[4:8] == b"ftyp":
        brand = head[8:12]
        if brand in (b"heic", b"heix", b"mif1", b"heim", b"heis"):
            return "image/heic"
        if brand == b"M4A " or declared.startswith("audio/"):
            return "audio/mp4"
        if brand == b"qt  ":
            return "video/quicktime"
        return "video/mp4"
    if head.startswith(b"ply"):
        return "application/ply"
    if len(data) > 132 and data[128:132] == b"DICM":
        return "application/dicom"
    if name.endswith(".stl") and len(data) > 84:
        return "model/stl"
    return None


def thumbnail(data: bytes, mime: str) -> bytes | None:
    if mime not in IMAGE_MIMES:
        return None
    try:
        with Image.open(io.BytesIO(data)) as img:
            img = ImageOps.exif_transpose(img)
            img.thumbnail((THUMB_PX, THUMB_PX))
            out = io.BytesIO()
            img.convert("RGB").save(out, "JPEG", quality=80, optimize=True)
            return out.getvalue()
    except Exception:
        return None


def downscale_jpeg(data: bytes, max_px: int = 1800, quality: int = 85) -> bytes:
    with Image.open(io.BytesIO(data)) as img:
        img = ImageOps.exif_transpose(img)
        img.thumbnail((max_px, max_px))
        out = io.BytesIO()
        img.convert("RGB").save(out, "JPEG", quality=quality)
        return out.getvalue()
