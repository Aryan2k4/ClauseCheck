"""Account endpoints. Unauthenticated mutations also require a browser-bound nonce."""

import secrets
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, insert, select, update

from ..repository import Row, log, now, one, page, uid
from ..schema_v1 import audit, sessions, spaces, users
from ..security import (
    COOKIE,
    CSRF,
    DUMMY,
    account,
    actor,
    admin,
    clear,
    client_ip,
    csrf,
    email,
    hash_token,
    issue,
    login_session,
    password,
    verify,
)

router = APIRouter(prefix="/api")


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Credentials(Input):
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)


class Change(Input):
    current: str = Field(max_length=128)
    password: str = Field(max_length=128)


class Reset(Input):
    token: str = Field(min_length=24, max_length=120)
    password: str = Field(max_length=128)


class Assign(Input):
    role: Literal["student", "policy_manager", "admin"]
    workspace: str = Field(max_length=36)


class Space(Input):
    name: str = Field(min_length=1, max_length=90)


@router.get("/session")
def session(req: Request, res: Response) -> Row:
    try:
        user = actor(req)
        return {"user": user, "csrf": req.cookies[CSRF], "origin": req.app.state.settings.origin}
    except (HTTPException, KeyError):
        nonce = req.cookies.get(CSRF) or secrets.token_urlsafe(32)
        if not nonce.isascii() or len(nonce) != 43:
            nonce = secrets.token_urlsafe(32)
        issue(res, CSRF, nonce, 1800)
        return {"csrf": nonce, "user": None}


@router.post("/register", status_code=201, dependencies=[Depends(csrf)])
def register(data: Credentials, req: Request) -> Row:
    db = req.app.state.db
    db.throttle("register", client_ip(req), 8, 600)
    with db.begin() as c:
        account(c, data.email, data.password)
    return {"registered": True}


@router.post("/login", dependencies=[Depends(csrf)])
def login(data: Credentials, req: Request, res: Response) -> Row:
    db = req.app.state.db
    address = email(data.email)
    limit = req.app.state.settings.login_limit
    db.throttle("login_ip", client_ip(req), limit * 3, 300)
    db.throttle("login_email", address, limit, 300)
    with db.begin() as c:
        found = (
            c.execute(select(users).where(users.c.email == address).with_for_update()).mappings().first()
        )
        valid = verify(found["password"] if found else DUMMY, data.password)
        if found and valid:
            log(c, "login.success", found["id"])
            return login_session(c, req, res, dict(found))
        log(c, "login.failed", found["id"] if found else None)
    raise HTTPException(401, "Incorrect email or password.")


@router.post("/logout")
def logout(req: Request, res: Response, user: Row = Depends(actor)) -> Row:
    with req.app.state.db.begin() as c:
        c.execute(delete(sessions).where(sessions.c.id == hash_token(req.cookies[COOKIE])))
        log(c, "logout", user["id"])
    clear(res)
    return {"signed_out": True}


@router.post("/password")
def change(data: Change, req: Request, res: Response, user: Row = Depends(actor)) -> Row:
    db = req.app.state.db
    db.throttle("password", user["id"], 6, 300)
    with db.begin() as c:
        current = one(c, select(users).where(users.c.id == user["id"]).with_for_update())
        if not verify(current["password"], data.current):
            raise HTTPException(403, "Incorrect current password.")
        if data.current == data.password:
            raise HTTPException(422, "Choose a different password.")
        c.execute(
            update(users)
            .where(users.c.id == user["id"])
            .values(password=password(data.password), reset=None, deadline=None)
        )
        c.execute(delete(sessions).where(sessions.c.owner == user["id"]))
        log(c, "password.changed", user["id"])
    clear(res)
    return {"signed_out": True}


@router.post("/recover", dependencies=[Depends(csrf)])
def recover(data: Reset, req: Request, res: Response) -> Row:
    db = req.app.state.db
    db.throttle("recover", client_ip(req), 8, 300)
    with db.begin() as c:
        who = c.scalar(
            update(users)
            .where(users.c.reset == hash_token(data.token), users.c.deadline > now())
            .values(password=password(data.password), reset=None, deadline=None)
            .returning(users.c.id)
        )
        if not who:
            raise HTTPException(400, "Invalid or expired code.")
        c.execute(delete(sessions).where(sessions.c.owner == who))
        log(c, "password.recovered", who)
    clear(res)
    return {"recovered": True}


@router.get("/users")
def accounts(
    req: Request,
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    user: Row = Depends(admin),
) -> Row:
    with req.app.state.db.begin() as c:
        return page(
            c,
            select(users.c.id, users.c.email, users.c.workspace, users.c.role, users.c.created).order_by(
                users.c.email
            ),
            offset,
            limit,
        )


@router.post("/users/{identity}/reset")
def issue_reset(identity: str, req: Request, user: Row = Depends(admin)) -> Row:
    if identity == user["id"]:
        raise HTTPException(409, "Use Change password for your own account.")
    token = secrets.token_urlsafe(32)
    with req.app.state.db.begin() as c:
        target = one(c, select(users).where(users.c.id == identity).with_for_update())
        if target["role"] == "admin":
            raise HTTPException(403, "Admin accounts require an operator reset.")
        c.execute(
            update(users)
            .where(users.c.id == identity)
            .values(
                reset=hash_token(token),
                deadline=now() + 900,
                password=password(secrets.token_urlsafe(48)),
            )
        )
        c.execute(delete(sessions).where(sessions.c.owner == identity))
        log(c, "password.reset_issued", user["id"], identity)
    return {"token": token, "valid_minutes": 15}


@router.post("/users/{identity}")
def assign(identity: str, data: Assign, req: Request, user: Row = Depends(admin)) -> Row:
    if identity == user["id"]:
        raise HTTPException(409, "You cannot change your own access.")
    with req.app.state.db.begin() as c:
        one(c, select(spaces.c.id).where(spaces.c.id == data.workspace))
        previous = one(c, select(users).where(users.c.id == identity).with_for_update())
        if previous["reset"] and data.role != "student":
            raise HTTPException(409, "The user must complete password recovery first.")
        if previous["role"] == "admin" and data.role != "admin":
            # An operator can always recover access even after a concurrent demotion.
            if previous["email"] == req.app.state.settings.admin_email:
                raise HTTPException(403, "Bootstrap administrator cannot be demoted.")
        c.execute(
            update(users)
            .where(users.c.id == identity)
            .values(role=data.role, workspace=data.workspace, reset=None, deadline=None)
        )
        c.execute(delete(sessions).where(sessions.c.owner == identity))
        log(c, "access." + data.role, user["id"], identity + "@" + data.workspace)
    return {"changed": True}


@router.get("/workspaces")
def list_spaces(
    req: Request,
    user: Row = Depends(admin),
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
) -> Row:
    with req.app.state.db.begin() as c:
        return page(c, select(spaces).order_by(spaces.c.name), offset, limit)


@router.post("/workspaces", status_code=201)
def create_space(data: Space, req: Request, user: Row = Depends(admin)) -> Row:
    if not data.name.strip():
        raise HTTPException(422, "Enter a workspace name.")
    workspace = uid()
    with req.app.state.db.begin() as c:
        c.execute(insert(spaces).values(id=workspace, name=data.name.strip(), created=now()))
        log(c, "workspace.created", user["id"], workspace)
    return {"id": workspace}


@router.get("/audit")
def audit_list(
    req: Request,
    offset: int = Query(0, ge=0),
    limit: int = Query(25, ge=1, le=100),
    user: Row = Depends(admin),
) -> Row:
    with req.app.state.db.begin() as c:
        return page(
            c,
            select(audit, users.c.email)
            .outerjoin(users, audit.c.actor == users.c.id)
            .order_by(audit.c.created.desc(), audit.c.id),
            offset,
            limit,
        )
