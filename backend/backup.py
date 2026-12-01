"""Encrypted backups kept somewhere other than this computer, and the restore that brings the clinic back on any machine.

    python backup.py now                          make a backup now
    python backup.py list                         show the backups in each backup place
    python backup.py verify [latest|NAME]         open one and count what is inside
    python backup.py restore [latest|NAME] [--dir FOLDER] [--db URL] [--force]

A backup is the whole database as JSON, gzipped and sealed with CHATTY_MASTER_KEY (AES-256-GCM), so the folder or
bucket holding it only ever sees scrambled bytes. With local file storage the encrypted files are mirrored too.
"""
import argparse
import asyncio
import gzip
import json
import re
import shutil
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import Date, DateTime, Uuid, func, select, text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

import config
import models
import storage
from database import Base, SessionLocal, async_url, engine

FORMAT = "chatty-backup-1"
AAD = b"chatty-backup"
SKIP_TABLES = {"auth_sessions"}
STATUS_KEY = "backup_status"
NAME = re.compile(r"chatty-\d{8}-\d{6}\.backup")


class BackupError(Exception):
    pass


def _encode(value):
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if hasattr(value, "tolist"):
        return value.tolist()
    return value


def _decode(column, value):
    if value is None:
        return None
    if isinstance(column.type, Uuid):
        return uuid.UUID(value)
    if isinstance(column.type, DateTime):
        return datetime.fromisoformat(value)
    if isinstance(column.type, Date):
        return date.fromisoformat(value)
    return value


async def dump(conn) -> bytes:
    tables = {}
    for table in Base.metadata.sorted_tables:
        if table.name in SKIP_TABLES:
            continue
        rows = (await conn.execute(select(table))).mappings().all()
        tables[table.name] = [{k: _encode(v) for k, v in row.items()} for row in rows]
    doc = {"format": FORMAT, "created_at": datetime.now(timezone.utc).isoformat(), "tables": tables}
    return gzip.compress(json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode())


def open_backup(sealed: bytes) -> dict:
    try:
        doc = json.loads(gzip.decompress(storage.unseal(sealed, AAD)))
    except storage.StorageError:
        raise
    except Exception:
        raise BackupError("This backup cannot be opened with this CHATTY_MASTER_KEY")
    if doc.get("format") != FORMAT:
        raise BackupError("This is not a Chatty backup")
    return doc


async def load_into(doc: dict, db_url: str, force: bool = False) -> dict[str, int]:
    eng = create_async_engine(async_url(db_url), poolclass=NullPool)
    counts: dict[str, int] = {}
    try:
        async with eng.begin() as conn:
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            await conn.run_sync(Base.metadata.create_all)
            if await conn.scalar(select(func.count()).select_from(models.Patient.__table__)) and not force:
                raise BackupError("That database already has patients. Use --force to replace everything in it.")
            for table in reversed(Base.metadata.sorted_tables):
                await conn.execute(table.delete())
            for table in Base.metadata.sorted_tables:
                rows = doc["tables"].get(table.name) or []
                decoded = [{k: _decode(table.c[k], v) for k, v in row.items() if k in table.c} for row in rows]
                for i in range(0, len(decoded), 500):
                    await conn.execute(table.insert(), decoded[i:i + 500])
                counts[table.name] = len(rows)
    finally:
        await eng.dispose()
    return counts


class FolderTarget:
    """Any folder: a Google Drive or OneDrive folder that syncs to the cloud, a USB drive, or a network share."""

    def __init__(self, root: Path):
        self.root = root
        self.snapshots = root / "snapshots"
        self.files = root / "files"

    def describe(self) -> str:
        return f"the folder {self.root}"

    def save(self, name: str, sealed: bytes) -> None:
        self.snapshots.mkdir(parents=True, exist_ok=True)
        part = self.snapshots / (name + ".part")
        part.write_bytes(sealed)
        part.replace(self.snapshots / name)

    def names(self) -> list[str]:
        return sorted(p.name for p in self.snapshots.glob("chatty-*.backup")) if self.snapshots.exists() else []

    def load(self, name: str) -> bytes:
        return (self.snapshots / name).read_bytes()

    def prune(self, keep: int) -> None:
        for name in self.names()[:-keep]:
            (self.snapshots / name).unlink(missing_ok=True)

    def mirror_files(self) -> int:
        """Files are already encrypted and never change, so copying the new ones is enough."""
        blobs = storage.blobs()
        if not isinstance(blobs, storage.LocalBlobs):
            return 0
        copied = 0
        for key in blobs.keys():
            dest = self.files / key[:2] / key
            if not dest.exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(blobs.path(key), dest)
                copied += 1
        return copied

    def restore_files(self) -> int:
        blobs, restored = storage.blobs(), 0
        for path in self.files.glob("??/*") if self.files.exists() else []:
            if re.fullmatch(r"[0-9a-f]{32}", path.name) and not blobs.exists(path.name):
                blobs.write(path.name, path.read_bytes())
                restored += 1
        return restored


class BucketTarget:
    """The S3-compatible bucket that already holds the files; database snapshots go under backups/."""

    def __init__(self):
        self.blobs = storage.blobs()
        self.prefix = f"{config.S3_PREFIX}backups/"

    def describe(self) -> str:
        return f"the bucket '{self.blobs.bucket}' (backups folder)"

    def save(self, name: str, sealed: bytes) -> None:
        self.blobs.client.put_object(Bucket=self.blobs.bucket, Key=self.prefix + name, Body=sealed)

    def names(self) -> list[str]:
        out = []
        for page in self.blobs.client.get_paginator("list_objects_v2").paginate(Bucket=self.blobs.bucket, Prefix=self.prefix):
            out += [o["Key"].removeprefix(self.prefix) for o in page.get("Contents", [])]
        return sorted(n for n in out if NAME.fullmatch(n))

    def load(self, name: str) -> bytes:
        return self.blobs.client.get_object(Bucket=self.blobs.bucket, Key=self.prefix + name)["Body"].read()

    def prune(self, keep: int) -> None:
        for name in self.names()[:-keep]:
            self.blobs.client.delete_object(Bucket=self.blobs.bucket, Key=self.prefix + name)

    def mirror_files(self) -> int:
        return 0

    def restore_files(self) -> int:
        return 0


def targets() -> list[FolderTarget | BucketTarget]:
    out: list[FolderTarget | BucketTarget] = []
    if config.BACKUP_DIR:
        out.append(FolderTarget(Path(config.BACKUP_DIR)))
    if config.STORAGE_BACKEND == "s3":
        out.append(BucketTarget())
    return out


async def load_status(db) -> dict:
    row = await db.get(models.Setting, STATUS_KEY)
    return dict(row.value) if row else {}


async def _save_status(patch: dict) -> None:
    async with SessionLocal() as db:
        row = await db.get(models.Setting, STATUS_KEY)
        if row is None:
            db.add(models.Setting(key=STATUS_KEY, value=patch))
        else:
            row.value = {**(row.value or {}), **patch}
        await db.commit()


_lock = asyncio.Lock()


async def run_backup(trigger: str = "manual") -> dict:
    places = targets()
    if not places:
        raise BackupError("No backup place is set. Set BACKUP_DIR to a folder that is not only on this computer "
                          "(a Google Drive or OneDrive folder, or a USB drive), or keep files in an S3 bucket.")
    async with _lock:
        now = datetime.now(timezone.utc)
        try:
            async with engine.connect() as conn:
                sealed = storage.seal(await dump(conn), AAD)
            name = now.strftime("chatty-%Y%m%d-%H%M%S.backup")
            files = 0
            for place in places:
                await asyncio.to_thread(place.save, name, sealed)
                files += await asyncio.to_thread(place.mirror_files)
                await asyncio.to_thread(place.prune, max(1, config.BACKUP_KEEP))
        except Exception as exc:
            await _save_status({"last_error": {"at": now.isoformat(), "error": str(exc)[:300]}})
            raise
        ok = {"at": now.isoformat(), "name": name, "bytes": len(sealed), "files_copied": files,
              "places": [p.describe() for p in places], "trigger": trigger}
        await _save_status({"last_ok": ok, "last_error": None})
        return ok


async def scheduler() -> None:
    """Checks every half hour, so a computer that is switched off at night still gets its daily backup the next morning."""
    await asyncio.sleep(30)
    while True:
        try:
            if targets():
                async with SessionLocal() as db:
                    last = ((await load_status(db)).get("last_ok") or {}).get("at")
                age = datetime.now(timezone.utc) - datetime.fromisoformat(last) if last else None
                if age is None or age > timedelta(hours=config.BACKUP_EVERY_HOURS):
                    await run_backup("scheduled")
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            print(f"Backup failed: {exc}")
        await asyncio.sleep(1800)


def _pick(place, which: str | None) -> str:
    names = place.names()
    if not names:
        raise BackupError(f"There are no backups in {place.describe()}")
    if which in (None, "latest"):
        return names[-1]
    if which in names:
        return which
    raise BackupError(f"{which} is not in {place.describe()}")


def _place(folder: str | None):
    if folder:
        return FolderTarget(Path(folder))
    places = targets()
    if not places:
        raise BackupError("No backup place is set: pass --dir FOLDER or set BACKUP_DIR")
    return places[0]


async def _cli(args) -> None:
    if args.command == "now":
        result = await run_backup("manual")
        print(f"Saved {result['name']} ({result['bytes'] // 1024} KB) to {', '.join(result['places'])}; "
              f"{result['files_copied']} new files copied.")
    elif args.command == "list":
        for place in targets() or [_place(args.dir)]:
            print(place.describe())
            for name in place.names():
                print("  ", name)
    elif args.command == "verify":
        place = _place(args.dir)
        name = _pick(place, args.which)
        doc = open_backup(place.load(name))
        print(f"{name}: made {doc['created_at']}")
        for table, rows in doc["tables"].items():
            print(f"  {table}: {len(rows)}")
    elif args.command == "restore":
        import init_db

        place = _place(args.dir)
        name = _pick(place, args.which)
        doc = open_backup(place.load(name))
        await init_db.main(reset=False)
        counts = await load_into(doc, args.db or config.ADMIN_DATABASE_URL or config.DATABASE_URL, force=args.force)
        files = await asyncio.to_thread(place.restore_files)
        print(f"Restored {name}: {counts.get('patients', 0)} patients, {counts.get('visits', 0)} visits, "
              f"{counts.get('documents', 0)} documents; {files} files copied back.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Chatty backups")
    parser.add_argument("command", choices=["now", "list", "verify", "restore"])
    parser.add_argument("which", nargs="?", default="latest", help="'latest' or a backup file name")
    parser.add_argument("--dir", help="restore or verify from this folder instead of BACKUP_DIR")
    parser.add_argument("--db", help="database URL to restore into (default: ADMIN_DATABASE_URL)")
    parser.add_argument("--force", action="store_true", help="replace a database that already has data")
    try:
        asyncio.run(_cli(parser.parse_args()))
    except (BackupError, storage.StorageError) as exc:
        raise SystemExit(f"Error: {exc}")
