import base64
import io
import os
import uuid

import asyncpg
import boto3
import pytest
from moto import mock_aws
from PIL import Image
from sqlalchemy import func, select

import backup
import config
import storage
from database import async_url, engine
from models import Document, Patient, Visit
from tests.conftest import ADMIN, DOCTOR

RESTORE_DB = "chatty_restore_test"


def png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (40, 30), (120, 160, 200)).save(buf, "PNG")
    return buf.getvalue()


def test_managed_postgres_urls_are_accepted():
    url = async_url("postgres://u:p@db.example.com:5432/clinic?sslmode=require&channel_binding=require")
    assert url == "postgresql+asyncpg://u:p@db.example.com:5432/clinic?ssl=require"
    assert async_url("postgresql://u@localhost/x") == "postgresql+asyncpg://u@localhost/x"


@pytest.fixture
def bucket(monkeypatch):
    with mock_aws():
        monkeypatch.setenv("S3_ACCESS_KEY_ID", "testing")
        monkeypatch.setenv("S3_SECRET_ACCESS_KEY", "testing")
        monkeypatch.setattr(config, "STORAGE_BACKEND", "s3")
        monkeypatch.setattr(config, "S3_BUCKET", "clinic-files")
        monkeypatch.setattr(config, "S3_REGION", "us-east-1")
        monkeypatch.setattr(storage, "_blobs", None)
        client = boto3.client("s3", region_name="us-east-1", aws_access_key_id="testing", aws_secret_access_key="testing")
        client.create_bucket(Bucket="clinic-files")
        yield client
        storage._blobs = None


def test_bucket_storage_only_ever_sees_scrambled_bytes(bucket):
    secret = b"Patient: Ramesh Kumar, RCT on 36"
    key = storage.put(secret)
    raw = bucket.get_object(Bucket="clinic-files", Key=f"{config.S3_PREFIX}blobs/{key[:2]}/{key}")["Body"].read()
    assert secret not in raw and raw.startswith(storage.MAGIC)
    assert storage.get(key) == secret
    storage.remove(key)
    assert not storage.blobs().exists(key)


def test_bucket_backups_list_and_prune(bucket):
    place = backup.BucketTarget()
    for i in range(4):
        place.save(f"chatty-2026120{i + 1}-220000.backup", b"x")
    place.prune(2)
    assert place.names() == ["chatty-20261203-220000.backup", "chatty-20261204-220000.backup"]


async def _counts(conn_engine) -> dict:
    async with conn_engine.connect() as conn:
        return {m.__tablename__: await conn.scalar(select(func.count()).select_from(m)) for m in (Patient, Visit, Document)}


async def test_backup_then_restore_on_another_machine(doctor, tmp_path, monkeypatch):
    pid = (await doctor.post("/api/patients", json={"name": "Backup Bhavana", "phone": "9000011111"})).json()["id"]
    r = await doctor.post("/api/visits", json={"patient_id": pid, "transcript": "Scaling done",
                                               "note": {"treatment_done": "Scaling done"}, "procedures": ["scaling"]})
    assert r.status_code == 200, r.text
    photo = png()
    doc = (await doctor.post("/api/documents", data={"patient_id": pid, "kind": "photo"}, files={"file": ("p.png", photo, "image/png")})).json()

    monkeypatch.setattr(config, "BACKUP_DIR", str(tmp_path / "drive"))
    status = await backup.run_backup("test")
    assert status["files_copied"] >= 2, "the photo and its thumbnail are mirrored"
    place = backup.FolderTarget(tmp_path / "drive")
    sealed = place.load(status["name"])
    assert b"Bhavana" not in sealed, "the backup file is encrypted"

    admin = await asyncpg.connect(f"{ADMIN}/postgres")
    await admin.execute(f'DROP DATABASE IF EXISTS "{RESTORE_DB}"')
    await admin.execute(f'CREATE DATABASE "{RESTORE_DB}"')
    await admin.close()
    target = f"{ADMIN}/{RESTORE_DB}"
    counts = await backup.load_into(backup.open_backup(sealed), target)
    assert counts["auth_sessions"] == 0, "login sessions are never restored"
    source = await _counts(engine)
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.pool import NullPool

    restored_engine = create_async_engine(async_url(target), poolclass=NullPool)
    assert await _counts(restored_engine) == source
    async with restored_engine.connect() as conn:
        assert await conn.scalar(select(func.count()).select_from(Visit).where(Visit.embedding.is_not(None))) >= 1
        blob_key = await conn.scalar(select(Document.blob_key).where(Document.id == uuid.UUID(doc["id"])))
    await restored_engine.dispose()

    with pytest.raises(backup.BackupError, match="already has patients"):
        await backup.load_into(backup.open_backup(sealed), target)

    monkeypatch.setattr(storage, "_blobs", storage.LocalBlobs(tmp_path / "new-computer"))
    assert place.restore_files() >= 2
    assert storage.get(blob_key) == photo

    monkeypatch.setenv("CHATTY_MASTER_KEY", base64.b64encode(os.urandom(32)).decode())
    with pytest.raises(backup.BackupError, match="cannot be opened"):
        backup.open_backup(sealed)


async def test_backup_needs_a_second_place(doctor, monkeypatch):
    monkeypatch.setattr(config, "BACKUP_DIR", "")
    r = await doctor.post("/api/admin/backup")
    assert r.status_code == 400 and "No backup place" in r.json()["detail"]
    data = (await doctor.get("/api/admin/data")).json()
    assert data["storage"]["backend"] == "local" and data["backup"]["places"] == []


async def test_recovery_kit_needs_the_doctors_password(doctor, make_client):
    assert (await doctor.post("/api/admin/recovery-kit", json={"password": "wrong"})).status_code == 403
    r = await doctor.post("/api/admin/recovery-kit", json={"password": DOCTOR["password"]})
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    kit = r.json()
    assert kit["key"] == os.environ["CHATTY_MASTER_KEY"] and "<svg" in kit["qr_svg"]
    desk = await make_client()
    await doctor.post("/api/admin/users", json={"role": "receptionist", "name": "Kit Desk", "username": "kitdesk", "password": "front-desk-2"})
    assert (await desk.post("/api/auth/login", json={"username": "kitdesk", "password": "front-desk-2"})).status_code == 200
    assert (await desk.post("/api/admin/recovery-kit", json={"password": "front-desk-2"})).status_code == 403
