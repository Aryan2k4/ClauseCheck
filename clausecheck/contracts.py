from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from .documents import Rule


class Query(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    question: str = Field(min_length=2, max_length=500)
    context: UUID | None = None
    mode: Literal["local", "quote"] = "local"


class Vote(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: Literal["up", "down"]


class Evidence(BaseModel):
    id: str
    source: str
    section: str
    version: int
    page: int
    part: int
    text: str
    scores: dict[str, float]


class Decision(BaseModel):
    status: str
    method: str
    answer: str
    reason: str
    citations: list[Evidence]
    candidates: list[Evidence]
    generated_tokens: int
    retrieval_ms: float
    generation_ms: float
    latency_ms: float
    retrieval_query: str | None = None
    retrieval_note: str | None = None
    follow_ups: dict[str, str] = Field(default_factory=dict)


class AnswerPart(Decision):
    question: str


class Answer(Decision):
    planner: str = "fresh retrieval"
    interpreted: str = ""
    request_id: UUID
    snapshot: str
    models: str
    status: Literal["answered", "ambiguous", "unsupported", "partial"]
    method: Literal["abstain", "quotation", "calculation", "flan-t5", "multi"]
    comparison: str = ""
    parts: list[AnswerPart] = Field(default_factory=list)


class Publication(BaseModel):
    rules: list[Rule] = Field(min_length=1, max_length=100)
