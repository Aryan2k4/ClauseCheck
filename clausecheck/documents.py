"""Turn a trusted publication into stable, page-aware, overlapping passages."""

import hashlib
import json
import re
from dataclasses import dataclass
from io import BytesIO

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pypdf import PdfReader

MAX_BYTES = 3_000_000
INDEX_VERSION = "words-100-overlap-20-v1"


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    source: str = Field(min_length=1, max_length=100)
    section: str = Field(min_length=1, max_length=100)
    version: int = Field(ge=1, le=2_147_483_647)
    text: str = Field(min_length=1, max_length=80_000)

    @field_validator("source", "section", "text")
    @classmethod
    def clean(cls, value):
        if "\x00" in value:
            raise ValueError("NUL characters are invalid")
        if not re.search(r"\w", value):
            raise ValueError("Supply a readable heading and policy text.")
        return value


def parse_file(name, content, source, section, version):
    if not content or len(content) > MAX_BYTES:
        raise ValueError("Choose a nonempty file of at most 3 MB.")
    if name.lower().endswith(".pdf"):
        try:
            pdf = PdfReader(BytesIO(content))
            if pdf.is_encrypted or len(pdf.pages) > 30:
                raise ValueError
            pages = []
            for page in pdf.pages:
                body = (page.extract_text() or "").replace("\f", " ").strip()
                if not body:
                    raise ValueError
                pages.append(body)
        except Exception as ex:
            raise ValueError(
                "Use a readable, unlocked PDF with text on every page, up to 30 pages. Scans require OCR."
            ) from ex
        text = "\f".join(pages)
    elif name.lower().endswith((".txt", ".md")):
        text = content.decode("utf-8-sig").replace("\f", " ")
    else:
        raise ValueError("Supported file formats are PDF, UTF-8 TXT and Markdown.")
    return Rule(source=source, section=section, version=version, text=text).model_dump()


def digest(value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


@dataclass(frozen=True)
class Passage:
    id: str
    source: str
    section: str
    version: int
    page: int
    part: int
    text: str

    def searchable(self):
        return f"{self.source} | {self.section}. {self.text}"


def chunk(row):
    for page, body in enumerate(row["text"].split("\f"), 1):
        matches = list(re.finditer(r"\S+", body))
        start = 0
        part = 1
        while start < len(matches):
            end = min(len(matches), start + 100)
            snippet = body[matches[start].start() : matches[end - 1].end()]
            ident = (row["source"], row["section"], row["version"], page, part, snippet)
            yield Passage("C-" + digest(ident)[:16], *ident)
            if end == len(matches):
                break
            start = end - 20
            part += 1
