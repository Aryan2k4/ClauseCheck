"""Transport boundary. Only the shell, assets, readiness and account entry are public."""

import json
import logging
import time
from contextlib import asynccontextmanager
from threading import BoundedSemaphore, Event, Thread
from typing import Any, AsyncIterator
from urllib.parse import urlparse
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from fetch_models import ROOT

from .config import Settings
from .documents import MAX_BYTES
from .models import load_models
from .repository import Database
from .routes import accounts, documents, questions
from .security import admin, bootstrap
from .services.ingest import run
from .services.retrieval import Catalogue
from .services.workflow import seed

LOG = logging.getLogger("cc")
if not LOG.handlers:
    LOG.addHandler(logging.StreamHandler())
LOG.setLevel(logging.INFO)
LOG.propagate = False


def error(status: int, message: str, rid: str, headers: dict[str, str] | None = None) -> JSONResponse:
    return JSONResponse(
        {"detail": message, "status": status, "request_id": rid}, status, headers=headers
    )


def create_app(db_url: object = None) -> FastAPI:
    settings = Settings.read(db_url)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        state = app.state
        state.settings = settings
        state.db = Database(settings)
        stop = Event()
        try:
            bootstrap(state.db, settings)
            if settings.demo:
                seed(state.db)
            state.models = load_models()
            state.catalogue = Catalogue(state.db, state.models, settings.redis_url)
            state.capacity = BoundedSemaphore(4)
            state.wake = Event()
            state.worker = Thread(target=run, args=(state.db, stop, state.wake), daemon=True)
            state.worker.start()
            yield
        finally:
            stop.set()
            if hasattr(state, "worker"):
                state.wake.set()
                state.worker.join(timeout=4)
                if state.catalogue.redis:
                    state.catalogue.redis.close()
            state.db.engine.dispose()

    app = FastAPI(
        title="ClauseCheck",
        version="2.0.0",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=[urlparse(settings.origin).hostname or "localhost"]
    )

    @app.exception_handler(StarletteHTTPException)
    async def rejected(req: Request, exc: StarletteHTTPException) -> JSONResponse:
        return error(exc.status_code, str(exc.detail), req.state.rid, dict(exc.headers or {}))

    @app.exception_handler(RequestValidationError)
    async def validation(req: Request, exc: RequestValidationError) -> JSONResponse:
        first = exc.errors()[0]
        return error(422, "Invalid input. " + str(first["msg"])[:140], req.state.rid)

    @app.exception_handler(ValueError)
    async def bad(req: Request, exc: ValueError) -> JSONResponse:
        return error(422, str(exc)[:200] if type(exc) is ValueError else "Invalid data.", req.state.rid)

    @app.middleware("http")
    async def boundary(req: Request, call_next: Any) -> Any:
        rid = uuid4().hex
        req.state.rid = rid
        start = time.perf_counter()
        origin = req.headers.get("origin")
        size = req.headers.get("content-length", "0")
        unsafe = req.method not in {"HEAD", "GET"}
        limit = (
            MAX_BYTES + 65536
            if req.url.path in ("/api/import", "/api/documents")
            else 1100000
            if req.url.path == "/api/publish"
            else 16384
        )
        fault = None
        try:
            if (
                req.url.scheme != "https"
                or (origin and origin != settings.origin)
                or req.headers.get("sec-fetch-site") == "cross-site"
            ):
                response = error(403, "Use the configured HTTPS origin.", rid)
            elif unsafe and (
                req.method != "POST"
                or "content-length" not in req.headers
                or "transfer-encoding" in req.headers
                or len(size) > 9
                or not size.isdigit()
                or int(size) > limit
            ):
                response = error(413, "Body or method not accepted. Maximum upload size is 3 MB.", rid)
            else:
                response = await call_next(req)
        except Exception as exc:
            fault = type(exc).__name__
            response = error(
                500, "Unexpected server error. Give the request ID to the administrator.", rid
            )
        for key, value in {
            "X-Request-Id": rid,
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Strict-Transport-Security": "max-age=86400",
            "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
            "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'; connect-src 'self'",
        }.items():
            response.headers[key] = value
        LOG.info(
            json.dumps(
                dict(
                    event="http",
                    id=rid,
                    method=req.method,
                    route=getattr(req.scope.get("route"), "path", "unknown"),
                    status=response.status_code,
                    elapsed_ms=round((time.perf_counter() - start) * 1000, 1),
                    fault=fault,
                )
            )
        )
        return response

    @app.get("/openapi.json", dependencies=[Depends(admin)], include_in_schema=False)
    def schema() -> dict[str, Any]:
        return app.openapi()

    @app.get("/")
    def home() -> FileResponse:
        return FileResponse(ROOT / "web" / "index.html")

    @app.get("/api/health")
    def health() -> dict[str, str]:
        from sqlalchemy import text

        with app.state.db.begin() as c:
            c.execute(text("SELECT 1"))
        if not app.state.worker.is_alive():
            raise HTTPException(503, "Ingestion is unavailable.")
        return {"status": "ready", "database": app.state.db.engine.dialect.name}

    for module in (accounts, documents, questions):
        app.include_router(module.router)

    @app.get("/assets/{name}", include_in_schema=False)
    def asset(name: str) -> FileResponse:
        if name not in {"theme.js", "style.css", "app.js", "mark.svg", "dm-sans.woff2"}:
            raise HTTPException(404, "Unknown asset.")
        return FileResponse(ROOT / "web" / name)

    return app


app = create_app()
