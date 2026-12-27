"""Transactional revision history, reusable vector cache and query telemetry."""

import os
from pathlib import Path
from threading import RLock
from time import time

import numpy as np
from sqlalchemy import (
    JSON,
    Column,
    Float,
    Integer,
    LargeBinary,
    MetaData,
    String,
    Table,
    Text,
    create_engine,
    func,
    insert,
    select,
    update,
)
from sqlalchemy.exc import IntegrityError

from catalog import build_catalog
from fetch_models import MODEL_SET, ROOT

from .corpus import SEED
from .documents import INDEX_VERSION, Rule, chunk, digest

meta = MetaData()
revisions = Table(
    "revisions",
    meta,
    Column("source", String(100), primary_key=True),
    Column("section", String(100), primary_key=True),
    Column("version", Integer, primary_key=True),
    Column("text", Text, nullable=False),
)
vectors = Table(
    "vectors",
    meta,
    Column("id", String(100), primary_key=True),
    Column("value", LargeBinary, nullable=False),
)
state = Table(
    "catalog_state",
    meta,
    Column("id", Integer, primary_key=True),
    Column("sequence", Integer, nullable=False),
)
events = Table(
    "query_log",
    meta,
    Column("id", String(36), primary_key=True),
    Column("timestamp", Float),
    Column("snapshot", String(32)),
    Column("outcome", String(30)),
    Column("method", String(40)),
    Column("ms", Float),
    Column("evidence", JSON),
    Column("feedback", String(10)),
)


class Conflict(Exception):
    pass


def database_url():
    directory = Path(os.getenv("CC_DATA", ROOT / "runtime"))
    directory.mkdir(exist_ok=True, parents=True)
    return os.getenv("CC_DATABASE_URL") or "sqlite:///" + (directory / "clausecheck.db").as_posix()


class Repository:
    def __init__(self, url=None):
        self.db = create_engine(url or database_url(), pool_pre_ping=True)
        meta.create_all(self.db)
        self.lock = RLock()
        self.cached = None
        self.sequence = -1
        with self.db.begin() as conn:
            if conn.scalar(select(state.c.sequence)) is None:
                conn.execute(insert(state).values(id=1, sequence=0))
                conn.execute(insert(revisions), SEED)

    def close(self):
        self.db.dispose()

    def counts(self):
        with self.db.connect() as conn:
            return conn.scalar(select(func.count()).select_from(revisions))

    @staticmethod
    def rows(conn):
        return [
            dict(r)
            for r in conn.execute(
                select(revisions).order_by(revisions.c.source, revisions.c.section, revisions.c.version)
            ).mappings()
        ]

    def history(self, source, section):
        with self.db.connect() as conn:
            return [
                dict(r)
                for r in conn.execute(
                    select(revisions)
                    .where(revisions.c.source == source, revisions.c.section == section)
                    .order_by(revisions.c.version.desc())
                ).mappings()
            ]

    def prepare(self, conn, rows, models):
        from .search import Index

        current, _ = build_catalog(rows)
        live = sorted(current.values(), key=lambda row: (row["source"], row["section"]))
        passages = [p for row in live for p in chunk(row)]
        if len(passages) > 1500:
            raise ValueError("Local profile allows at most 1,500 active passages.")
        names = [f"{MODEL_SET}:{INDEX_VERSION}:{p.id}" for p in passages]
        saved = {}
        for pos in range(0, len(names), 400):
            saved.update(
                dict(conn.execute(select(vectors).where(vectors.c.id.in_(names[pos : pos + 400]))).all())
            )
        missing = [(name, p.searchable()) for name, p in zip(names, passages) if name not in saved]
        if missing:
            data = models.embed([s for _, s in missing])
            new = [
                {"id": name, "value": v.astype("<f4").tobytes()} for (name, _), v in zip(missing, data)
            ]
            conn.execute(insert(vectors), new)
            saved.update({r["id"]: r["value"] for r in new})
        matrix = np.stack([np.frombuffer(saved[n], dtype="<f4") for n in names])
        version = digest([INDEX_VERSION, MODEL_SET, live])[:12]
        return Index(passages, matrix, version, models)

    def index(self, models):
        with self.lock, self.db.begin() as conn:
            seq = conn.execute(select(state.c.sequence)).scalar_one()
            if seq != self.sequence:
                idx = self.prepare(conn, self.rows(conn), models)
                self.cached, self.sequence = idx, seq
            return self.cached

    def publish(self, rows, models):
        """Validate every row before committing. Queries only see complete snapshots."""
        batch = [Rule.model_validate(row).model_dump() for row in rows]
        if not batch or len(batch) > 100 or sum(len(r["text"]) for r in batch) > 200_000:
            raise ValueError("Supply 1 to 100 rows totalling at most 200,000 characters.")
        try:
            with self.lock:
                with self.db.begin() as conn:
                    conn.execute(
                        update(state).where(state.c.id == 1).values(sequence=state.c.sequence + 1)
                    )
                    existing = self.rows(conn)
                    try:
                        _, actions = build_catalog(existing + batch)
                    except ValueError as err:
                        raise Conflict(
                            "Different text already exists for this revision. Check the source and version."
                        ) from err
                    decisions = actions[len(existing) :]
                    new = [r for r, d in zip(batch, decisions) if d != "SKIP DUPLICATE"]
                    if new:
                        conn.execute(insert(revisions), new)
                    idx = self.prepare(conn, existing + new, models)
                    seq = conn.execute(select(state.c.sequence)).scalar_one()
                self.cached, self.sequence = idx, seq
                return dict(
                    added=len(new),
                    decisions=decisions,
                    snapshot=idx.snapshot,
                    passages=len(idx.passages),
                )
        except IntegrityError as err:
            raise Conflict("Concurrent change. Review the version and retry.") from err

    def record(self, result):
        with self.db.begin() as conn:
            conn.execute(
                insert(events).values(
                    id=result["request_id"],
                    timestamp=time(),
                    snapshot=result["snapshot"],
                    outcome=result["status"],
                    method=result["method"],
                    ms=result["latency_ms"],
                    evidence=[p["id"] for p in result["citations"]],
                )
            )

    def vote(self, request_id, value):
        with self.db.begin() as conn:
            return conn.execute(
                update(events).where(events.c.id == request_id).values(feedback=value)
            ).rowcount

    def stats(self):
        with self.db.connect() as conn:
            rows = conn.execute(
                select(events.c.outcome, events.c.ms, events.c.feedback)
                .order_by(events.c.timestamp.desc())
                .limit(200)
            ).all()
        return dict(
            queries=len(rows),
            answered=sum(r.outcome == "answered" for r in rows),
            partial=sum(r.outcome == "partial" for r in rows),
            helpful=sum(r.feedback == "up" for r in rows),
            rated=sum(bool(r.feedback) for r in rows),
            p95_ms=round(float(np.percentile([r.ms for r in rows], 95)), 1) if rows else None,
        )
