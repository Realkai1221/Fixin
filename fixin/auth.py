"""Single-lab accounts and revocable, opaque browser sessions."""

import hashlib
import secrets
import time
import unicodedata
import uuid
from collections import deque
from functools import lru_cache
from threading import Lock
from typing import Annotated, Literal

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import ForeignKey, String, delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from .db import Base, get_db

router = APIRouter(prefix="/api")
Database = Annotated[Session, Depends(get_db)]
COOKIE = "fixin_session"
LIFETIME = 7 * 24 * 60 * 60
hasher = PasswordHasher()
dummy_hash = hasher.hash(secrets.token_urlsafe(32))


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(48), unique=True)
    login_key: Mapped[str] = mapped_column(String(144), unique=True)
    password_hash: Mapped[str]
    role: Mapped[str] = mapped_column(String(12), default="user")


class Setup(Base):
    __tablename__ = "auth_setup"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)


class LoginSession(Base):
    __tablename__ = "auth_sessions"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    expires: Mapped[int] = mapped_column(index=True)


def public_user(user: User) -> dict:
    return {"id": user.id, "name": user.name, "role": user.role}


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def optional_user(request: Request, db: Database) -> User | None:
    token = request.cookies.get(COOKIE)
    if not token:
        return None
    return db.scalar(
        select(User).join(LoginSession).where(
            LoginSession.digest == digest(token), LoginSession.expires > int(time.time())
        )
    )


def current_user(user: User | None = Depends(optional_user)) -> User:
    if user is None:
        raise HTTPException(401, "请先登录。")
    return user


def engineer_required(user: User = Depends(current_user)) -> User:
    if user.role not in ("admin", "engineer"):
        raise HTTPException(403, "此操作需要工程师权限。")
    return user


def admin_required(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, "此操作需要管理员权限。")
    return user


# Reserve attempts before expensive password checks, including concurrent ones.
rate_lock = Lock()


@lru_cache(maxsize=4096)
def recent_attempts(address: str, action: str) -> deque:
    return deque()


def credentials(request: Request, body: Annotated[object, Body()]) -> tuple[str, str]:
    ip = request.client.host if request.client else "local"
    now = time.monotonic()
    with rate_lock:
        attempts = recent_attempts(ip, request.url.path)
        while attempts and attempts[0] <= now - 60:
            attempts.popleft()
        if len(attempts) >= 15:
            raise HTTPException(429, "操作过于频繁，请稍后再试。", headers={"Retry-After": "60"})
        attempts.append(now)

    # Handle auth validation locally so validation messages never echo credentials.
    if not isinstance(body, dict) or not isinstance(body.get("name"), str):
        raise HTTPException(422, "请填写账号名称。")
    name = unicodedata.normalize("NFKC", body["name"]).strip()
    if not 1 <= len(name) <= 48 or not name.isprintable():
        raise HTTPException(422, "账号名称需为 1 至 48 个可见字符。")
    password = body.get("password")
    if not isinstance(password, str) or not 8 <= len(password) <= 256 or not password.strip():
        raise HTTPException(422, "密码需为 8 至 256 个字符，且不能全为空格。")
    return name, password


def issue_session(db: Session, user: User, request: Request, response: Response) -> dict:
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    previous = digest(request.cookies.get(COOKIE, ""))
    db.execute(delete(LoginSession).where(
        (LoginSession.digest == previous) | (LoginSession.expires <= now)
    ))
    db.add(LoginSession(digest=digest(token), user_id=user.id, expires=now + LIFETIME))
    result = public_user(user)
    db.commit()
    response.set_cookie(
        COOKIE, token, max_age=LIFETIME, httponly=True, samesite="strict",
        secure=request.url.scheme == "https",
    )
    return {"user": result}


@router.get("/me")
def me(db: Database, user: User | None = Depends(optional_user)):
    return {"user": public_user(user) if user else None, "needs_setup": db.get(Setup, 1) is None}


@router.post("/register")
def register(request: Request, response: Response, db: Database,
             values: tuple[str, str] = Depends(credentials)):
    name, password = values
    password_hash = hasher.hash(password)
    # Exactly one transaction can claim the singleton and create the first admin.
    role = "user"
    if db.get(Setup, 1) is None:
        db.add(Setup(id=1))
        try:
            db.flush()
            role = "admin"
        except IntegrityError:
            db.rollback()
            if db.get(Setup, 1) is None:
                raise
    user = User(name=name, login_key=name.casefold(), password_hash=password_hash, role=role)
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "该账号名称已被使用。") from None
    return issue_session(db, user, request, response)


@router.post("/login")
def login(request: Request, response: Response, db: Database,
          values: tuple[str, str] = Depends(credentials)):
    name, password = values
    user = db.scalar(select(User).where(User.login_key == name.casefold()))
    try:
        valid = hasher.verify(user.password_hash if user else dummy_hash, password)
    except VerificationError:
        valid = False
    if user is None or not valid:
        raise HTTPException(401, "账号或密码有误。")
    if hasher.check_needs_rehash(user.password_hash):
        user.password_hash = hasher.hash(password)
    return issue_session(db, user, request, response)


@router.post("/logout")
def logout(request: Request, response: Response, db: Database):
    value = digest(request.cookies.get(COOKIE, ""))
    db.execute(delete(LoginSession).where(LoginSession.digest == value))
    db.commit()
    response.delete_cookie(COOKIE, httponly=True, samesite="strict", secure=request.url.scheme == "https")
    return {"ok": True}


@router.get("/users")
def list_users(db: Database, admin: User = Depends(admin_required)):
    return {"users": [public_user(user) for user in db.scalars(select(User).order_by(User.name))]}


class RoleChange(BaseModel):
    role: Literal["engineer", "user"]


@router.patch("/users/{id}")
def change_role(id: str, body: RoleChange, db: Database, admin: User = Depends(admin_required)):
    user = db.get(User, id)
    if not user:
        raise HTTPException(404, "找不到该账号。")
    if user.role == "admin":
        raise HTTPException(403, "管理员角色不可更改。")
    if user.role != body.role:
        user.role = body.role
        db.execute(delete(LoginSession).where(LoginSession.user_id == id))
        db.commit()
    return {"user": public_user(user)}
