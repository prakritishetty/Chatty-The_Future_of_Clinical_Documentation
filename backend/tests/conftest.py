import asyncio
import base64
import os
import sys
import tempfile
from pathlib import Path

import pytest

TEST_DB = "chatty_test"
ADMIN = "postgresql://postgres@127.0.0.1:54329"

os.environ.update({
    "DATABASE_URL": f"{ADMIN}/{TEST_DB}",
    "AI_PROVIDER": "rules",
    "NVIDIA_API_KEY": "",
    "STORAGE_BACKEND": "local",
    "BACKUP_DIR": "",
    "EMBEDDINGS": "hash",
    "RUN_WORKERS": "0",
    "DB_NULLPOOL": "1",
    "PBKDF2_ITERATIONS": "1000",
    "CHATTY_MASTER_KEY": base64.b64encode(os.urandom(32)).decode(),
    "STORAGE_DIR": tempfile.mkdtemp(prefix="chatty-test-"),
})
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import asyncpg  # noqa: E402
import httpx  # noqa: E402
from sqlalchemy import text  # noqa: E402

DOCTOR = {"name": "Dr. Sandhya", "username": "sandhya", "password": "s3cret-pass", "clinic_name": "Total Dental Care"}


async def _prepare() -> None:
    conn = await asyncpg.connect(f"{ADMIN}/postgres")
    if not await conn.fetchval("select 1 from pg_database where datname = $1", TEST_DB):
        await conn.execute(f'CREATE DATABASE "{TEST_DB}"')
    await conn.close()
    import models  # noqa: F401
    from database import Base, engine

    async with engine.begin() as c:
        await c.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await c.run_sync(Base.metadata.drop_all)
        await c.run_sync(Base.metadata.create_all)


asyncio.run(_prepare())


@pytest.fixture
async def make_client():
    from main import app

    clients = []

    async def factory(headers: dict | None = None) -> httpx.AsyncClient:
        client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
            headers={"X-Chatty": "1"} if headers is None else headers,
        )
        clients.append(client)
        return client

    yield factory
    for client in clients:
        await client.aclose()


@pytest.fixture
async def doctor(make_client):
    client = await make_client()
    status = (await client.get("/api/auth/setup-status")).json()
    if status["needs_setup"]:
        r = await client.post("/api/auth/setup", json=DOCTOR)
    else:
        r = await client.post("/api/auth/login", json={"username": DOCTOR["username"], "password": DOCTOR["password"]})
    assert r.status_code == 200, r.text
    return client
