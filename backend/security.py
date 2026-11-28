import base64
import hashlib
import hmac
import os
import re
import secrets
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

import config
from database import get_db
from models import AuthSession, User

COOKIE_NAME = "chatty_session"
PBKDF2_ITERATIONS = int(os.getenv("PBKDF2_ITERATIONS", "600000"))
STAFF_ROLES = ("doctor", "receptionist")
INVITE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${_b64(salt)}${_b64(digest)}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored:
        return False
    try:
        algo, iterations, salt_b64, digest_b64 = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), base64.b64decode(salt_b64), int(iterations))
        return hmac.compare_digest(digest, base64.b64decode(digest_b64))
    except (ValueError, TypeError):
        return False


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def normalize_phone(raw: str | None) -> str | None:
    if not raw:
        return None
    digits = re.sub(r"\D", "", raw)
    if len(digits) < 10:
        return digits or None
    return digits[-10:]


def normalize_username(raw: str) -> str:
    value = raw.strip().lower()
    if re.fullmatch(r"[+\d\s\-()]{10,}", value):
        return normalize_phone(value) or value
    return value


def new_invite_code() -> str:
    return "".join(secrets.choice(INVITE_ALPHABET) for _ in range(8))


def validate_password(password: str) -> None:
    if len(password) < 6:
        raise HTTPException(400, "Password must be at least 6 characters")
    if len(password) > 128:
        raise HTTPException(400, "Password is too long")


class RateLimiter:
    """In-memory sliding window. Enough for a single clinic server process."""

    def __init__(self, limit: int, window_s: int):
        self.limit = limit
        self.window = window_s
        self.hits: dict[str, deque] = defaultdict(deque)

    def _trim(self, key: str) -> deque:
        q = self.hits[key]
        cutoff = time.monotonic() - self.window
        while q and q[0] < cutoff:
            q.popleft()
        return q

    def blocked(self, key: str) -> bool:
        return len(self._trim(key)) >= self.limit

    def hit(self, key: str) -> None:
        self._trim(key).append(time.monotonic())

    def reset(self, key: str) -> None:
        self.hits.pop(key, None)


failed_logins = RateLimiter(limit=5, window_s=15 * 60)
ip_attempts = RateLimiter(limit=40, window_s=15 * 60)


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


async def start_session(db: AsyncSession, user: User, response: Response) -> None:
    token = secrets.token_urlsafe(32)
    expires = datetime.now(timezone.utc) + timedelta(days=config.SESSION_DAYS)
    db.add(AuthSession(token_hash=sha256_hex(token), user_id=user.id, expires_at=expires))
    user.last_login_at = datetime.now(timezone.utc)
    await db.commit()
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=config.SESSION_DAYS * 86400,
        httponly=True,
        secure=config.COOKIE_SECURE,
        samesite="lax",
        path="/",
    )


async def end_session(db: AsyncSession, request: Request, response: Response) -> None:
    token = request.cookies.get(COOKIE_NAME)
    if token:
        await db.execute(delete(AuthSession).where(AuthSession.token_hash == sha256_hex(token)))
        await db.commit()
    response.delete_cookie(COOKIE_NAME, path="/")


async def current_user(request: Request, db: AsyncSession = Depends(get_db)) -> User:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        raise HTTPException(401, "Not signed in")
    row = (
        await db.execute(
            select(User, AuthSession)
            .join(AuthSession, AuthSession.user_id == User.id)
            .where(AuthSession.token_hash == sha256_hex(token))
        )
    ).first()
    if not row:
        raise HTTPException(401, "Session expired")
    user, session = row
    if session.expires_at < datetime.now(timezone.utc) or not user.is_active:
        raise HTTPException(401, "Session expired")
    return user


def require_roles(*roles: str):
    async def dependency(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(403, "You do not have access to this")
        return user

    return dependency


require_staff = require_roles(*STAFF_ROLES)
require_doctor = require_roles("doctor")
require_patient = require_roles("patient")
