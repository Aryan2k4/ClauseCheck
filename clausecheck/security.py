"""Opaque sessions, role dependencies, password policy, and CSRF validation."""

import hmac
import re
import secrets
from hashlib import sha256
from typing import Any

from argon2 import PasswordHasher, Type
from argon2.exceptions import VerificationError
from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import Connection, delete, insert, select

from .config import Settings
from .repository import MAIN, Database, Row, log, now, uid
from .schema_v1 import sessions, users

HASHER = PasswordHasher(type=Type.ID, time_cost=3, memory_cost=65536, parallelism=2)
DUMMY = HASHER.hash(secrets.token_urlsafe(30))
COOKIE = "__Host-cc-session"
CSRF = "__Host-cc-csrf"


def hash_token(value: str) -> str:
    return sha256(value.encode()).hexdigest()


def password(value: str) -> str:
    if not 12 <= len(value) <= 128 or not value.strip():
        raise HTTPException(422, "Use a password with 12 to 128 characters.")
    return HASHER.hash(value)


def verify(encoded: str, value: str) -> bool:
    try:
        return HASHER.verify(encoded, value)
    except (VerificationError, ValueError):
        return False


def email(value: str) -> str:
    value = value.strip().lower()
    if not re.fullmatch(r"[a-z0-9._+%-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+", value) or len(value) > 254:
        raise HTTPException(422, "Enter a valid email address.")
    return value


def account(c: Connection, address: str, secret: str, role: str = "student") -> str:
    identity = uid()
    c.execute(
        insert(users).values(
            id=identity,
            workspace=MAIN,
            email=email(address),
            role=role,
            password=password(secret),
            created=now(),
        )
    )
    log(c, "account.created", identity, role)
    return identity


def bootstrap(db: Database, s: Settings) -> None:
    with db.begin() as c:
        if c.scalar(select(users.c.id).where(users.c.role == "admin").limit(1)):
            return
        if not s.admin_email or not s.admin_password:
            raise RuntimeError(
                "First run needs CC_ADMIN_EMAIL and CC_ADMIN_PASSWORD. Run python configure.py."
            )
        account(c, s.admin_email, s.admin_password, "admin")


def public(user: Any) -> Row:
    return {k: user[k] for k in ("id", "email", "workspace", "role")}


def issue(res: Response, name: str, value: str, life: int) -> None:
    res.set_cookie(name, value, max_age=life, httponly=True, secure=True, samesite="strict", path="/")


def clear(res: Response) -> None:
    for name in (COOKIE, CSRF):
        res.delete_cookie(name, path="/", secure=True, httponly=True, samesite="strict")


def csrf(req: Request) -> str:
    token = req.cookies.get(CSRF, "")
    if not re.fullmatch("[A-Za-z0-9_-]{43}", token) or not hmac.compare_digest(
        token.encode(), req.headers.get("x-csrf-token", "").encode()
    ):
        raise HTTPException(403, "Invalid security token. Refresh the page.")
    return token


def login_session(c: Connection, req: Request, res: Response, user: Row) -> Row:
    lifetime = req.app.state.settings.session_seconds
    token, nonce = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    c.execute(
        delete(sessions).where(
            (sessions.c.expires <= now()) | (sessions.c.id == hash_token(req.cookies.get(COOKIE, "")))
        )
    )
    c.execute(
        insert(sessions).values(
            id=hash_token(token),
            owner=user["id"],
            csrf=hash_token(nonce),
            expires=now() + lifetime,
            created=now(),
        )
    )
    issue(res, COOKIE, token, lifetime)
    issue(res, CSRF, nonce, lifetime)
    return {"user": public(user), "csrf": nonce}


def actor(req: Request) -> Row:
    key = hash_token(req.cookies.get(COOKIE, ""))
    with req.app.state.db.begin() as c:
        row = (
            c.execute(
                select(users.c.id, users.c.email, users.c.workspace, users.c.role, sessions.c.csrf)
                .join(sessions, sessions.c.owner == users.c.id)
                .where(sessions.c.id == key, sessions.c.expires > now())
            )
            .mappings()
            .first()
        )
    if not row:
        raise HTTPException(401, "Please sign in again.")
    if req.method not in {"GET", "HEAD"} and not hmac.compare_digest(hash_token(csrf(req)), row["csrf"]):
        raise HTTPException(403, "Session token mismatch. Refresh the page.")
    return public(row)


def manager(user: Row = Depends(actor)) -> Row:
    if user["role"] not in {"policy_manager", "admin"}:
        raise HTTPException(403, "Policy manager access required.")
    return user


def admin(user: Row = Depends(actor)) -> Row:
    if user["role"] != "admin":
        raise HTTPException(403, "Administrator access required.")
    return user


def client_ip(req: Request) -> str:
    return req.client.host if req.client else "unknown"
