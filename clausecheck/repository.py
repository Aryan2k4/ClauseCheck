"""Transactions, workspace predicates, migrations, status history and audit."""

from collections.abc import Iterator
from contextlib import contextmanager
from time import time
from typing import Any
from uuid import uuid4

from alembic import command
from alembic.config import Config
from fastapi import HTTPException
from sqlalchemy import (
    Connection,
    Table,
    create_engine,
    delete,
    event,
    insert,
    select,
    text,
    update,
)
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as lite_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import StaticPool

from fetch_models import ROOT

from .config import Settings
from .documents import digest
from .schema_v1 import audit, docs, history, rates, spaces, updates

Row = dict[str, Any]
MAIN = "public"


def uid() -> str:
    return str(uuid4())


def now() -> float:
    return time()


def one(conn: Connection, query: Any) -> Row:
    row = conn.execute(query).mappings().first()
    if row is None:
        raise HTTPException(404, "Record not found.")
    return dict(row)


def page(conn: Connection, q: Any, offset: int, limit: int) -> Row:
    rows = conn.execute(q.limit(limit + 1).offset(offset)).mappings().all()
    return {"items": [dict(row) for row in rows[:limit]], "offset": offset, "more": len(rows) > limit}


def log(conn: Connection, action: str, actor: str | None = None, target: str | None = None) -> None:
    conn.execute(
        insert(audit).values(id=uid(), action=action, actor=actor, target=target, created=now())
    )


def transition(
    conn: Connection, workspace: str, entity: str, status: str, actor: str | None = None
) -> None:
    conn.execute(
        insert(updates).values(
            id=uid(), workspace=workspace, entity=entity, status=status, actor=actor, created=now()
        )
    )
    log(conn, "status." + status, actor, entity)


def timeline(conn: Connection, user: Row, entity: str) -> list[Row]:
    return [
        dict(r)
        for r in conn.execute(
            select(updates.c.status, updates.c.created)
            .where(updates.c.workspace == user["workspace"], updates.c.entity == entity)
            .order_by(updates.c.created, updates.c.id)
        ).mappings()
    ]


def upsert(conn: Connection, table: Table) -> Any:
    return (pg_insert if conn.dialect.name == "postgresql" else lite_insert)(table)


def permitted(user: Row) -> Any:
    scope = (
        (docs.c.workspace == user["workspace"]) & (docs.c.status == "published") & (docs.c.active == 1)
    )
    if user["role"] == "student":
        scope &= docs.c.audience == "campus"
    return scope


def mine(user: Row) -> Any:
    scope = (history.c.owner == user["id"]) & (history.c.workspace == user["workspace"])
    return scope & history.c.staff.is_(False) if user["role"] == "student" else scope


def lock_space(c: Connection, workspace: str) -> None:
    c.execute(update(spaces).where(spaces.c.id == workspace).values(name=spaces.c.name))


class Database:
    def __init__(self, s: Settings) -> None:
        options: Row = {"pool_pre_ping": True, "hide_parameters": True}
        if s.db_url.startswith("sqlite"):
            options["connect_args"] = {"check_same_thread": False, "timeout": 20}
            if s.db_url in ("sqlite://", "sqlite:///:memory:"):
                options["poolclass"] = StaticPool
        self.engine = create_engine(s.db_url, **options)
        if self.engine.dialect.name == "sqlite":

            @event.listens_for(self.engine, "connect")
            def configure(db: Any, *_: Any) -> None:
                db.execute("PRAGMA foreign_keys=ON")
                db.execute("PRAGMA journal_mode=WAL")

        with self.engine.begin() as c:
            if c.dialect.name == "postgresql":
                c.execute(text("SELECT pg_advisory_xact_lock(8720112)"))
            cfg = Config(str(ROOT / "alembic.ini"))
            cfg.attributes["connection"] = c
            command.upgrade(cfg, "head")
            c.execute(
                upsert(c, spaces).values(id=MAIN, name="Campus", created=now()).on_conflict_do_nothing()
            )

    @contextmanager
    def begin(self) -> Iterator[Connection]:
        try:
            with self.engine.begin() as c:
                yield c
        except IntegrityError as err:
            raise HTTPException(409, "Duplicate or concurrent change. Refresh and retry.") from err

    def throttle(self, action: str, key: str, limit: int, window: int = 60) -> None:
        instant = now()
        bucket = int(instant // window)
        identity = digest([action, key, bucket])
        with self.begin() as c:
            c.execute(delete(rates).where(rates.c.expires < instant))
            statement = upsert(c, rates).values(id=identity, hits=1, expires=(bucket + 1) * window)
            hits = c.scalar(
                statement.on_conflict_do_update(
                    index_elements=[rates.c.id], set_={"hits": rates.c.hits + 1}
                ).returning(rates.c.hits)
            )
        if hits and hits > limit:
            raise HTTPException(
                429,
                "Too many attempts. Please try again later.",
                headers={"Retry-After": str(int((bucket + 1) * window - instant) + 1)},
            )
