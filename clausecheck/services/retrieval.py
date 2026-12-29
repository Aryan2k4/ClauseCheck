"""One permission-filtered snapshot. No query text or answers stored in Redis."""

from collections import OrderedDict
from threading import RLock
from typing import Any
from uuid import uuid4

import numpy as np
from redis import Redis, RedisError
from sqlalchemy import select

from fetch_models import MODEL_SET

from ..context import resolve as resolve
from ..documents import INDEX_VERSION, chunk, digest
from ..repository import Database, Row, permitted, upsert
from ..schema_v1 import docs, vectors
from ..search import Index


class Catalogue:
    def __init__(self, db: Database, models: Any, url: str) -> None:
        self.db = db
        self.models = models
        self.lock = RLock()
        self.cache: OrderedDict[str, Index] = OrderedDict()
        self.redis = (
            Redis.from_url(url, socket_timeout=0.4, socket_connect_timeout=0.4, retry_on_timeout=False)
            if url
            else None
        )

    def snapshot(self, user: Row) -> Index | None:
        with self.db.begin() as c:
            q = (
                select(docs.c.source, docs.c.section, docs.c.version, docs.c.text)
                .where(permitted(user))
                .order_by(docs.c.source, docs.c.section)
            )
            live = [dict(r) for r in c.execute(q).mappings()]
        if not live:
            return None
        version = digest([INDEX_VERSION, MODEL_SET, live])
        key = digest([user["workspace"], user["role"], version])
        with self.lock:
            if key in self.cache:
                self.cache.move_to_end(key)
                return self.cache[key]
            passages = [p for row in live for p in chunk(row)]
            names = [digest([user["workspace"], MODEL_SET, INDEX_VERSION, p.id]) for p in passages]
            matrix = self.matrix(passages, names)
            idx = Index(passages, matrix, version[:12], self.models)
            if self.redis:
                idx.rank = ranker(idx, self.redis, user["workspace"], user["role"])
            if self.db.engine.dialect.name == "postgresql":
                # Exact pgvector cosine over *only* the permitted IDs. Stable order
                # makes quantised score ties reproducible across both backends.
                def dense(v: Any) -> Any:
                    with self.db.begin() as conn:
                        scores = {
                            key: score
                            for key, score in conn.execute(
                                select(vectors.c.id, 1 - vectors.c.embedding.cosine_distance(v)).where(
                                    vectors.c.id.in_(names)
                                )
                            ).all()
                        }
                    return np.array([scores[n] for n in names], dtype=np.float32)

                idx.distance_search = dense
            self.cache[key] = idx
            if len(self.cache) > 8:
                self.cache.popitem(last=False)
            return idx

    def matrix(self, passages: list[Any], names: list[str]) -> Any:
        pg = self.db.engine.dialect.name == "postgresql"
        with self.db.begin() as c:
            saved = {
                key: value for key, value in c.execute(select(vectors).where(vectors.c.id.in_(names)))
            }
            missing = [(name, p) for name, p in zip(names, passages, strict=True) if name not in saved]
            if missing:
                for i in range(0, len(missing), 32):
                    block = missing[i : i + 32]
                    matrix = self.models.embed([p.searchable() for _, p in block])
                    for (name, _), v in zip(block, matrix, strict=True):
                        saved[name] = v if pg else v.astype("<f4").tobytes()
                    c.execute(
                        upsert(c, vectors).on_conflict_do_nothing(),
                        [{"id": name, "embedding": saved[name]} for name, _ in block],
                    )
        return np.stack([saved[n] if pg else np.frombuffer(saved[n], dtype="<f4") for n in names])

    def ask(self, user: Row, question: str, mode: str, prior: Row | None) -> Row:
        idx = self.snapshot(user)
        if not idx:
            return dict(
                status="unsupported",
                method="abstain",
                request_id=str(uuid4()),
                snapshot="empty",
                models=MODEL_SET,
                answer="There are no published policies available to you.",
                reason="Ask a policy manager to add a document.",
                citations=[],
                candidates=[],
                parts=[],
                generated_tokens=0,
                generation_ms=0,
                retrieval_ms=0,
                latency_ms=0,
            )
        resolved, planner = resolve(idx, question, prior, mode)
        result = idx.ask(resolved, mode)
        result["interpreted"] = resolved
        result["planner"] = planner
        return result


def ranker(idx: Index, client: Redis, workspace: str, role: str) -> Any:
    import json

    def cached(query: str) -> Row:
        key = "cc:rank:" + digest([workspace, role, idx.snapshot, query, MODEL_SET, INDEX_VERSION])
        try:
            raw = client.get(key)
            if isinstance(raw, bytes):
                data = json.loads(raw)
                if data["hybrid"] and all(
                    idx.passages[h["position"]].id == h["id"] for h in data["hybrid"]
                ):
                    return dict(data)
        except (RedisError, KeyError, ValueError, TypeError, IndexError):
            pass
        result = idx._rank(query)
        try:
            client.setex(key, 300, json.dumps(result))
        except RedisError:
            pass
        return result

    return cached
