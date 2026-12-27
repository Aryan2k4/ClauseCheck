"""Version 1 table definitions. Keep frozen for migration reproducibility."""

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    JSON,
    Boolean,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
)
from sqlalchemy import Column as Col

meta = MetaData()
ID = String(36)


def pk() -> Col:
    return Col("id", ID, primary_key=True)


def tenant() -> Col:
    return Col("workspace", ID, ForeignKey("spaces.id"), nullable=False, index=True)


def owner() -> Col:
    return Col("owner", ID, ForeignKey("accounts.id"), nullable=False, index=True)


def stamp() -> Col:
    return Col("created", Float, nullable=False)


spaces = Table("spaces", meta, pk(), Col("name", String(90), nullable=False, unique=True), stamp())
users = Table(
    "accounts",
    meta,
    pk(),
    tenant(),
    Col("email", String(254), unique=True, nullable=False),
    Col("role", String(20), nullable=False),
    Col("password", Text, nullable=False),
    Col("reset", String(64), unique=True),
    Col("deadline", Float),
    stamp(),
)
sessions = Table(
    "sessions",
    meta,
    Col("id", String(64), primary_key=True),
    owner(),
    Col("csrf", String(64), nullable=False),
    Col("expires", Float, index=True, nullable=False),
    stamp(),
)
audit = Table(
    "audit_trail",
    meta,
    pk(),
    Col("actor", String(36)),
    Col("action", String(80), nullable=False),
    Col("target", String(120)),
    stamp(),
)
rates = Table(
    "request_buckets",
    meta,
    Col("id", String(64), primary_key=True),
    Col("hits", Integer, nullable=False),
    Col("expires", Float, index=True),
)
docs = Table(
    "policy_documents",
    meta,
    pk(),
    tenant(),
    Col("source", String(100), nullable=False),
    Col("section", String(100), nullable=False),
    Col("version", Integer, nullable=False),
    Col("audience", String(16), nullable=False),
    Col("status", String(20), nullable=False, index=True),
    Col("active", Integer),
    Col("released", Boolean, nullable=False, default=False),
    Col("demo", Boolean, nullable=False),
    Col("text", Text),
    Col("error", String(260)),
    Col("filename", String(160)),
    Col("payload", LargeBinary),
    Col("updated", Float, nullable=False),
    stamp(),
    UniqueConstraint("workspace", "source", "section", "version", name="unique_revision"),
    UniqueConstraint("workspace", "source", "section", "active", name="one_live_version"),
)
vectors = Table(
    "passage_vectors",
    meta,
    Col("id", String(128), primary_key=True),
    Col("embedding", Vector(384).with_variant(LargeBinary(), "sqlite"), nullable=False),
)
history = Table(
    "questions",
    meta,
    pk(),
    tenant(),
    owner(),
    Col("question", String(500), nullable=False),
    Col("context", ID),
    Col("result", JSON, nullable=False),
    Col("status", String(20), nullable=False),
    Col("ms", Float),
    Col("feedback", String(6)),
    Col("staff", Boolean, nullable=False),
    stamp(),
)
tickets = Table(
    "escalations",
    meta,
    pk(),
    tenant(),
    owner(),
    Col("question_id", ID, ForeignKey("questions.id"), unique=True, nullable=False),
    Col("message", Text, nullable=False),
    Col("reply", Text),
    Col("status", String(20), nullable=False),
    stamp(),
)
updates = Table(
    "status_changes",
    meta,
    pk(),
    tenant(),
    Col("entity", ID, nullable=False, index=True),
    Col("actor", ID),
    Col("status", String(20), nullable=False),
    stamp(),
)
notes = Table(
    "notifications",
    meta,
    pk(),
    tenant(),
    owner(),
    Col("ticket", ID, ForeignKey("escalations.id"), nullable=False),
    Col("seen", Boolean, nullable=False),
    stamp(),
)
Index("by_owner_date", history.c.owner, history.c.created)
