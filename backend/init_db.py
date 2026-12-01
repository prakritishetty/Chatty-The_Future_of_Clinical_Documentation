"""Create (or with --reset, recreate) the schema, grant the app role, and make sure an encryption key exists.

Run with a superuser connection: ADMIN_DATABASE_URL (falls back to DATABASE_URL).
"""
import argparse
import asyncio
import os
import re
from urllib.parse import urlparse

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

import config
import models  # noqa: F401  (registers the tables)
import storage
from database import Base, async_url

LEGACY_TABLES = ["visit_notes", "stt_feedback", "financials", "custom_trends", "appointments", "patients"]


def ensure_master_key() -> None:
    if os.getenv("CHATTY_MASTER_KEY"):
        return
    if os.getenv("CHATTY_REQUIRE_KEY"):
        # In a container a key written to .env vanishes with the container, and every file with it.
        raise SystemExit("CHATTY_MASTER_KEY is missing. Set it as a secret (python -c \"import storage; "
                         "print(storage.new_master_key())\") and keep a copy in the recovery kit.")
    env_path = config.BASE_DIR / ".env"
    key = storage.new_master_key()
    with open(env_path, "a", encoding="utf-8") as fh:
        fh.write("\n# Encrypts every stored file. Back this up separately: without it, files cannot be read.\n")
        fh.write(f"CHATTY_MASTER_KEY={key}\n")
    os.environ["CHATTY_MASTER_KEY"] = key
    print(f"Created CHATTY_MASTER_KEY in {env_path}. Print the recovery kit in Settings and keep it safe.")


async def main(reset: bool) -> None:
    ensure_master_key()
    admin_url = config.ADMIN_DATABASE_URL or config.DATABASE_URL
    engine = create_async_engine(async_url(admin_url))
    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        if reset:
            for table in LEGACY_TABLES:
                await conn.execute(text(f'DROP TABLE IF EXISTS "{table}" CASCADE'))
            await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
        app_role = urlparse(config.DATABASE_URL).username
        admin_role = urlparse(admin_url).username
        if app_role and app_role != admin_role:
            if not re.fullmatch(r"[a-z_][a-z0-9_]*", app_role):
                raise SystemExit(f"Refusing to grant to unusual role name {app_role!r}")
            await conn.execute(text(f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {app_role}"))
            print(f"Granted data access to {app_role}")
    await engine.dispose()
    print("Database ready.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="drop all app tables first (deletes data)")
    asyncio.run(main(parser.parse_args().reset))
