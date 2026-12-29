"""Read-only deployment. Shares the campus retrieval engine, never its accounts or data."""

import os
import time
from collections import deque
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from threading import BoundedSemaphore

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from catalog import build_catalog
from clausecheck.corpus import SEED
from clausecheck.documents import INDEX_VERSION, chunk, digest
from clausecheck.models import Models
from fetch_models import MODEL_SET, ROOT
from public_demo.desk import TopicExpired, Topics, compare_versions

ASSETS = Path(__file__).parent / "site"


def build_index():
    # Load the largest ONNX graph before importing the sparse search dependencies.
    models = Models(extractive_only=True)
    from clausecheck.search import Index

    current, _ = build_catalog(SEED)
    rows = [current[key] for key in sorted(current)]
    passages = [p for row in rows for p in chunk(row)]
    matrix = models.embed([p.searchable() for p in passages])
    return Index(passages, matrix, digest([INDEX_VERSION, MODEL_SET, rows])[:12], models)


@asynccontextmanager
async def lifespan(app):
    app.state.index = build_index()
    app.state.topics = Topics(app.state.index)
    app.state.slot = BoundedSemaphore(1)
    app.state.requests = deque()
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def boundary(request: Request, call_next):
    response = None
    if request.method == "POST":
        host = os.environ.get("RENDER_EXTERNAL_HOSTNAME")
        origin = f"https://{host}" if host else str(request.base_url).rstrip("/")
        headers = request.headers
        size = headers.get("content-length", "")
        if (
            headers.get("origin") != origin
            or headers.get("sec-fetch-site", "same-origin") != "same-origin"
        ):
            response = JSONResponse({"detail": "Open the demo to ask a question."}, 403)
        elif not size.isdigit() or len(size) > 5 or int(size) > 4096 or "transfer-encoding" in headers:
            response = JSONResponse({"detail": "Use a shorter question."}, 413)
        elif headers.get("content-type", "").split(";")[0] != "application/json":
            response = JSONResponse({"detail": "Expected a JSON question."}, 415)
    if response is None:
        response = await call_next(request)
    response.headers.update(
        {
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'",
            "Referrer-Policy": "no-referrer",
            "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
        }
    )
    return response


@app.get("/")
def home():
    return FileResponse(ASSETS / "index.html")


@app.get("/assets/{name}")
def brand(name: str):
    if name not in ("mark.svg", "dm-sans.woff2", "newsreader.woff2", "subjects.svg"):
        raise HTTPException(404)
    return FileResponse(ROOT / "web" / name)


@app.get("/health")
async def ready():
    return {"status": "ready", "passages": len(app.state.index.passages)}


@app.get("/api/sources")
async def sources():
    return [asdict(row) for row in app.state.index.passages]


@app.get("/api/revisions/{passage_id}")
async def revisions(passage_id: str):
    current = app.state.topics.active.get(passage_id)
    if current is None:
        raise HTTPException(404, "Choose a current sample source.")
    return {
        "id": current.id,
        "version": current.version,
        "previous": compare_versions(current, SEED),
    }


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    question: str = Field(min_length=1, max_length=500)
    context: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9_-]{32}$")


@app.post("/api/ask")
async def ask(item: Question):
    state = app.state
    now = time.monotonic()
    while state.requests and now - state.requests[0] >= 60:
        state.requests.popleft()
    if len(state.requests) >= 30 or not state.slot.acquire(blocking=False):
        raise HTTPException(429, "The demo is busy. Try again shortly.", headers={"Retry-After": "5"})
    state.requests.append(now)
    try:
        interpreted, planner = state.topics.expand(state.index, item.question, item.context, now)
        # Zero generation budget. Keep interpretation, clarification and citation checks.
        result = await run_in_threadpool(state.index.ask, interpreted, timeout=0)
        result.update(interpreted=interpreted, planner=planner)
        for part in result.get("parts", [result]):
            state.topics.offer(state.index, part, part.get("question", interpreted), time.monotonic())
        return result
    except TopicExpired as err:
        raise HTTPException(409, str(err)) from err
    except ValueError as err:
        raise HTTPException(422, "Use up to eight short questions in plain English.") from err
    finally:
        state.slot.release()


app.mount("/static", StaticFiles(directory=ASSETS), name="static")
