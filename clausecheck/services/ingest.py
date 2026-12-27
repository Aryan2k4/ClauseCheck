"""Persist an upload before parsing it. A worker can recover interrupted jobs."""

import json
import os
import re
import subprocess
import sys
from pathlib import PureWindowsPath
from threading import Event

from sqlalchemy import select, update

from ..documents import MAX_BYTES, Rule
from ..repository import Database, Row, now, transition
from ..schema_v1 import docs

TYPES = {
    ".txt": {"text/plain"},
    ".md": {"text/plain", "text/markdown", "text/x-markdown"},
    ".pdf": {"application/pdf"},
}


def validate(name: str, kind: str, data: bytes) -> str:
    path = PureWindowsPath(name)
    ext = path.suffix.lower()
    if (
        not re.fullmatch(r"[\w][\w .()-]{0,135}", name)
        or path.name != name
        or re.match(r"(?i)^(?:con|prn|aux|nul|com[1-9]|lpt[1-9])\.", name)
        or ".." in name
        or ext not in TYPES
        or kind.split(";")[0].lower() not in TYPES[ext]
    ):
        raise ValueError("Choose a plain filename and a matching TXT, MD or PDF type.")
    if not 0 < len(data) <= MAX_BYTES:
        raise ValueError("File must be nonempty and at most 3 MB.")
    if ext == ".pdf":
        if not data.startswith(b"%PDF-") or b"%%EOF" not in data[-2048:]:
            raise ValueError("This is not a complete PDF.")
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError as err:
            raise ValueError("Expected UTF-8 text.") from err
        if (
            not text.strip()
            or re.search(r"[\x00-\x08\x0b-\x0c\x0e-\x1f]", text)
            or text.startswith("%PDF")
        ):
            raise ValueError("Expected readable plain text.")
    return name


def extract(row: Row) -> str:
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "clausecheck.services.extract",
            PureWindowsPath(row["filename"]).suffix.lower(),
        ],
        input=row["payload"],
        env={
            k: v
            for k, v in os.environ.items()
            if k
            in {
                "PATH",
                "Path",
                "SYSTEMROOT",
                "SystemRoot",
                "WINDIR",
                "TEMP",
                "TMP",
                "PYTHONUTF8",
                "PYTHONPYCACHEPREFIX",
                "TESSDATA_PREFIX",
                "OMP_THREAD_LIMIT",
                "OPENBLAS_NUM_THREADS",
            }
        },
        capture_output=True,
        timeout=100,
        check=False,
    )
    if proc.returncode != 0:
        raise ValueError(
            "Could not read this file. Check page count, selectable text or OCR availability."
        )
    result = json.loads(proc.stdout)
    if "error" in result:
        raise ValueError(result["error"])
    if not 0 < len(result["text"].strip()) <= 80000:
        raise ValueError("Supply at most 80,000 extracted characters.")
    return Rule(
        source=row["source"], section=row["section"], version=row["version"], text=result["text"]
    ).text


def claim(db: Database) -> Row | None:
    with db.begin() as c:
        ready = (docs.c.status == "uploaded") | (
            (docs.c.status == "processing") & (docs.c.updated < now() - 180)
        )
        item = c.scalar(
            select(docs.c.id)
            .where(ready)
            .order_by(docs.c.created)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if not item:
            return None
        row = (
            c.execute(
                update(docs)
                .where(ready, docs.c.id == item)
                .values(status="processing", updated=now())
                .returning(docs)
            )
            .mappings()
            .first()
        )
        if not row:
            return None
        transition(c, row["workspace"], item, "processing")
        return dict(row)


def process(db: Database) -> bool:
    row = claim(db)
    if not row:
        return False
    try:
        body = extract(row)
        status, error = "draft", None
    except (ValueError, subprocess.SubprocessError, OSError) as exc:
        status, body = "failed", None
        error = (
            str(exc)[:235]
            if isinstance(exc, ValueError)
            else "Parsing timed out or the extractor was unavailable."
        )
    with db.begin() as c:
        changed = c.execute(
            update(docs)
            .where(
                docs.c.id == row["id"], docs.c.status == "processing", docs.c.updated == row["updated"]
            )
            .values(status=status, error=error, text=body, payload=None, updated=now())
        )
        if changed.rowcount:
            transition(c, row["workspace"], row["id"], status)
    return True


def run(db: Database, stop: Event, wake: Event) -> None:
    import logging

    while not stop.is_set():
        try:
            if process(db):
                continue
        except Exception as exc:
            logging.getLogger("cc").warning("worker.%s", type(exc).__name__)
        wake.wait(3)
        wake.clear()
