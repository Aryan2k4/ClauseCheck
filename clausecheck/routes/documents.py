"""Review, publication, authorised sources, and optional privileged batch API."""

import hmac
from dataclasses import asdict
from typing import Literal

from fastapi import APIRouter, Depends, Form, Header, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from ..contracts import Publication
from ..documents import MAX_BYTES, Rule
from ..repository import Row, one, page, permitted, timeline
from ..schema_v1 import docs
from ..security import actor, admin, manager
from ..services.ingest import extract, validate
from ..services.workflow import add, move, publish_batch

router = APIRouter(prefix="/api")
columns = [
    docs.c[k]
    for k in (
        "id",
        "source",
        "section",
        "version",
        "audience",
        "status",
        "created",
        "updated",
        "error",
        "demo",
        "filename",
    )
]


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["draft", "review", "published", "archived"]


@router.get("/documents")
def documents(
    req: Request,
    user: Row = Depends(manager),
    status: Literal[
        "review", "all", "draft", "published", "failed", "archived", "processing", "uploaded"
    ] = "all",
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> Row:
    q = select(*columns).where(docs.c.workspace == user["workspace"])
    if status != "all":
        q = q.where(docs.c.status == status)
    with req.app.state.db.begin() as c:
        return page(c, q.order_by(docs.c.updated.desc(), docs.c.id), offset, limit)


@router.post("/documents", status_code=202)
def upload(
    req: Request,
    file: UploadFile,
    source: str = Form(...),
    section: str = Form(...),
    version: int = Form(..., ge=1),
    audience: Literal["staff", "campus"] = Form("campus"),
    user: Row = Depends(manager),
) -> Row:
    app = req.app.state
    app.db.throttle("upload", user["id"], 15)
    data = file.file.read(MAX_BYTES + 1)
    name = validate(file.filename or "", file.content_type or "", data)
    fields = Rule(source=source, section=section, version=version, text="pending").model_dump(
        exclude={"text"}
    )
    with app.db.begin() as c:
        identity = add(
            c,
            user["workspace"],
            fields,
            "uploaded",
            user["id"],
            filename=name,
            payload=data,
            audience=audience,
        )
    app.wake.set()
    return {"id": identity, "status": "uploaded"}


@router.get("/documents/{identity}")
def detail(identity: str, req: Request, user: Row = Depends(manager)) -> Row:
    with req.app.state.db.begin() as c:
        row = one(
            c,
            select(*columns, docs.c.text).where(
                docs.c.workspace == user["workspace"], docs.c.id == identity
            ),
        )
        return {**row, "timeline": timeline(c, user, identity)}


@router.post("/documents/{identity}")
def change(identity: str, data: Action, req: Request, user: Row = Depends(manager)) -> Row:
    with req.app.state.db.begin() as c:
        move(c, user["workspace"], identity, data.status, user["id"])
    return {"status": data.status}


@router.get("/sources")
def sources(
    req: Request,
    user: Row = Depends(actor),
    q: str = Query("", max_length=80),
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
) -> Row:
    query = select(*columns).where(permitted(user))
    if q.strip():
        query = query.where(
            docs.c.source.icontains(q, autoescape=True)
            | docs.c.section.icontains(q, autoescape=True)
            | docs.c.text.icontains(q, autoescape=True)
        )
    with req.app.state.db.begin() as c:
        return page(c, query.order_by(docs.c.source, docs.c.section), offset, limit)


@router.get("/sources/{identity}")
def source(identity: str, req: Request, user: Row = Depends(actor)) -> Row:
    with req.app.state.db.begin() as c:
        return one(c, select(*columns, docs.c.text).where(permitted(user), docs.c.id == identity))


@router.get("/passages")
def passages(
    req: Request,
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1500),
    user: Row = Depends(actor),
) -> Row:
    idx = req.app.state.catalogue.snapshot(user)
    if not idx:
        return {"snapshot": "empty", "passages": [], "more": False}
    return {
        "snapshot": idx.snapshot,
        "passages": [asdict(p) for p in idx.passages[offset : offset + limit]],
        "more": len(idx.passages) > offset + limit,
    }


@router.get("/history")
def versions(
    req: Request,
    source: str,
    section: str,
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    user: Row = Depends(manager),
) -> list[Row]:
    with req.app.state.db.begin() as c:
        items = page(
            c,
            select(*columns, docs.c.text)
            .where(
                docs.c.workspace == user["workspace"],
                docs.c.source == source,
                docs.c.section == section,
                docs.c.status.in_(["published", "archived"]),
            )
            .order_by(docs.c.version.desc()),
            offset,
            limit,
        )["items"]
        if not items:
            raise HTTPException(404, "Unknown section.")
        return items


def batch_admin(req: Request, authorization: str = Header(""), user: Row = Depends(admin)) -> Row:
    token = req.app.state.settings.legacy_key
    if not token or not hmac.compare_digest(authorization.encode(), f"Bearer {token}".encode()):
        raise HTTPException(401, "An additional publisher credential is required.")
    return user


def commit(req: Request, user: Row, rows: list[Row]) -> Row:
    with req.app.state.db.begin() as c:
        result = publish_batch(c, user["workspace"], rows, user["id"])
    idx = req.app.state.catalogue.snapshot(user)
    return {**result, "snapshot": idx.snapshot, "passages": len(idx.passages)}


@router.post("/publish")
def publish(req: Request, payload: Publication, user: Row = Depends(batch_admin)) -> Row:
    return commit(req, user, [r.model_dump() for r in payload.rules])


@router.post("/import")
def direct_import(
    req: Request,
    file: UploadFile,
    source: str = Form(...),
    section: str = Form(...),
    version: int = Form(..., ge=1),
    user: Row = Depends(batch_admin),
) -> Row:
    payload = file.file.read(MAX_BYTES + 1)
    name = validate(file.filename or "", file.content_type or "", payload)
    row = Rule(source=source, section=section, version=version, text="pending").model_dump()
    row["text"] = extract({**row, "filename": name, "payload": payload})
    return commit(req, user, [row])
