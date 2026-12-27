"""One immutable revision per heading and version. Only publication replaces a live rule."""

from typing import Any

from fastapi import HTTPException
from sqlalchemy import Connection, func, insert, select, update

from ..corpus import SEED
from ..documents import Rule, chunk
from ..repository import MAIN, Database, Row, lock_space, log, now, one, transition, uid
from ..schema_v1 import docs


def add(c: Connection, workspace: str, data: Row, status: str, actor: str | None, **attrs: Any) -> str:
    identity = uid()
    values = {
        "id": identity,
        "workspace": workspace,
        "created": now(),
        "updated": now(),
        "status": status,
        "active": None,
        "demo": False,
        "audience": "campus",
        **data,
        **attrs,
    }
    c.execute(insert(docs).values(**values))
    transition(c, workspace, identity, status, actor)
    return identity


def state(c: Connection, item: Row, status: str, actor: str | None) -> None:
    c.execute(
        update(docs)
        .where(docs.c.id == item["id"])
        .values(
            status=status,
            released=status == "published" or item["released"],
            active=1 if status == "published" else None,
            updated=now(),
        )
    )
    transition(c, item["workspace"], item["id"], status, actor)


def move(c: Connection, workspace: str, identity: str, target: str, actor: str | None) -> None:
    lock_space(c, workspace)
    row = one(c, select(docs).where(docs.c.id == identity, docs.c.workspace == workspace))
    allowed = {
        "draft": {"review", "archived"},
        "review": {"draft", "published", "archived"},
        "published": {"archived"},
        "failed": {"archived"},
    }
    if target not in allowed.get(row["status"], set()):
        raise HTTPException(409, "Invalid transition. Refresh the document status.")
    if target == "published":
        same = (
            (docs.c.workspace == workspace)
            & (docs.c.source == row["source"])
            & (docs.c.section == row["section"])
        )
        latest = c.scalar(select(func.max(docs.c.version)).where(same, docs.c.released.is_(True)))
        if latest and latest >= row["version"]:
            raise HTTPException(409, "Publish a higher revision number.")
        old = c.execute(select(docs).where(same, docs.c.active == 1)).mappings().first()
        if old:
            state(c, dict(old), "archived", actor)
        texts = c.execute(
            select(docs.c.text).where(docs.c.workspace == workspace, docs.c.active == 1)
        ).scalars()
        if (
            sum(
                1
                for text in [*texts, row["text"]]
                for _ in chunk({"source": "", "section": "", "version": 1, "text": text})
            )
            > 1500
        ):
            raise HTTPException(
                409, "Archive unused material first. Limit of 1,500 passages per workspace."
            )
    state(c, row, target, actor)


def publish_batch(
    c: Connection, workspace: str, rows: list[Row], actor: str | None, demo: bool = False
) -> Row:
    lock_space(c, workspace)
    if not 1 <= len(rows) <= 100 or sum(len(r["text"]) for r in rows) > 200000:
        raise HTTPException(422, "Limit of 100 rules and 200,000 characters.")
    added = 0
    decisions = []
    for data in rows:
        rule = Rule.model_validate(data).model_dump()
        same = (
            (docs.c.workspace == workspace)
            & (docs.c.source == rule["source"])
            & (docs.c.section == rule["section"])
        )
        found = c.execute(select(docs).where(same, docs.c.version == rule["version"])).mappings().first()
        if found:
            if found["text"] != rule["text"] or found["status"] not in ("published", "archived"):
                raise HTTPException(409, "Revision conflict. No changes applied.")
            decisions.append("SKIP DUPLICATE")
            continue
        highest = c.scalar(select(func.max(docs.c.version)).where(same, docs.c.released.is_(True)))
        if highest and highest >= rule["version"]:
            add(c, workspace, rule, "archived", actor, demo=demo)
            decisions.append("SKIP OLDER")
        else:
            identity = add(c, workspace, rule, "draft", actor, demo=demo)
            move(c, workspace, identity, "review", actor)
            move(c, workspace, identity, "published", actor)
            decisions.append("REPLACE" if highest else "ADD")
        added += 1
    log(c, "demo.seed" if demo else "batch.publish", actor, str(added))
    return {"added": added, "decisions": decisions}


def seed(db: Database) -> int:
    with db.begin() as c:
        lock_space(c, MAIN)
        if c.scalar(select(docs.c.id).where(docs.c.workspace == MAIN).limit(1)):
            return 0
        return int(publish_batch(c, MAIN, SEED, None, True)["added"])
