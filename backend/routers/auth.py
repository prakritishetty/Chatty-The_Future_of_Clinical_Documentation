from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from common import clinic_settings
from database import get_db
from models import Setting, User
from security import (
    client_ip,
    current_user,
    end_session,
    failed_logins,
    hash_password,
    ip_attempts,
    normalize_username,
    sha256_hex,
    start_session,
    validate_password,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginBody(BaseModel):
    username: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=128)


class SetupBody(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    username: str = Field(min_length=3, max_length=120)
    password: str
    clinic_name: str = Field(default="", max_length=120)


class ActivateBody(BaseModel):
    username: str = Field(min_length=1, max_length=120)
    code: str = Field(min_length=4, max_length=20)
    password: str


class PasswordBody(BaseModel):
    current: str
    new: str


def ser_user(u: User) -> dict:
    return {
        "id": str(u.id),
        "role": u.role,
        "name": u.name,
        "username": u.username,
        "patient_id": str(u.patient_id) if u.patient_id else None,
    }


@router.get("/setup-status")
async def setup_status(db: AsyncSession = Depends(get_db)):
    count = await db.scalar(select(func.count()).select_from(User).where(User.role == "doctor"))
    return {"needs_setup": count == 0}


@router.post("/setup")
async def setup(body: SetupBody, response: Response, db: AsyncSession = Depends(get_db)):
    if await db.scalar(select(func.count()).select_from(User)) > 0:
        raise HTTPException(409, "This clinic is already set up")
    validate_password(body.password)
    user = User(role="doctor", name=body.name.strip(), username=normalize_username(body.username),
                password_hash=hash_password(body.password))
    db.add(user)
    if body.clinic_name.strip():
        settings = await clinic_settings(db)
        settings.update(clinic_name=body.clinic_name.strip(), doctor_name=body.name.strip())
        await db.merge(Setting(key="clinic", value=settings))
    await db.flush()
    await start_session(db, user, response)
    return ser_user(user)


@router.post("/login")
async def login(body: LoginBody, request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    username = normalize_username(body.username)
    ip = client_ip(request)
    if failed_logins.blocked(username) or ip_attempts.blocked(ip):
        raise HTTPException(429, "Too many attempts. Please wait 15 minutes and try again.")
    user = await db.scalar(select(User).where(User.username == username))
    if not user or not user.is_active or not verify_password(body.password, user.password_hash):
        failed_logins.hit(username)
        ip_attempts.hit(ip)
        raise HTTPException(401, "Wrong username or password")
    failed_logins.reset(username)
    await start_session(db, user, response)
    return ser_user(user)


@router.post("/logout")
async def logout(request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    await end_session(db, request, response)
    return {"ok": True}


@router.get("/me")
async def me(user: User = Depends(current_user)):
    return ser_user(user)


@router.post("/activate")
async def activate(body: ActivateBody, request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    username = normalize_username(body.username)
    ip = client_ip(request)
    if failed_logins.blocked(username) or ip_attempts.blocked(ip):
        raise HTTPException(429, "Too many attempts. Please wait 15 minutes and try again.")
    user = await db.scalar(select(User).where(User.username == username))
    code_hash = sha256_hex(body.code.strip().upper().replace("-", ""))
    valid = (
        user is not None
        and user.invite_hash == code_hash
        and user.invite_expires_at is not None
        and user.invite_expires_at > datetime.now(timezone.utc)
    )
    if not valid:
        failed_logins.hit(username)
        ip_attempts.hit(ip)
        raise HTTPException(400, "This invite link is invalid or has expired. Ask the clinic for a new one.")
    validate_password(body.password)
    user.password_hash = hash_password(body.password)
    user.invite_hash = None
    user.invite_expires_at = None
    user.is_active = True
    failed_logins.reset(username)
    await start_session(db, user, response)
    return ser_user(user)


@router.post("/password")
async def change_password(body: PasswordBody, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    if not verify_password(body.current, user.password_hash):
        raise HTTPException(400, "Current password is wrong")
    validate_password(body.new)
    user.password_hash = hash_password(body.new)
    await db.commit()
    return {"ok": True}
