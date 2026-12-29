"""Transient follow-ups and version comparisons for the fictional public corpus."""

import re
import secrets
from collections import OrderedDict
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any


class TopicExpired(Exception):
    pass


@dataclass(frozen=True)
class Topic:
    snapshot: str
    passage: str
    subject: str
    expires: float


class Topics:
    """Bounded memory for explicit topic selection. No question or previous answer stored."""

    def __init__(self, index: Any, capacity: int = 256, ttl: int = 600):
        self.active = {p.id: p for p in index.passages}
        self.items: OrderedDict[str, Topic] = OrderedDict()
        self.capacity = capacity
        self.ttl = ttl

    def expire(self, now: float) -> None:
        while self.items and next(iter(self.items.values())).expires <= now:
            self.items.popitem(last=False)

    def offer(self, index: Any, part: dict, query: str, now: float) -> None:
        from clausecheck.planning import terms

        self.expire(now)
        if part["status"] != "answered" or len(part["citations"]) != 1:
            return
        passage = self.active.get(part["citations"][0]["id"])
        if not passage:
            return
        subject = index.planner.anchor(query).casefold()
        # An anchor must have a real topic and be present in the selected rule.
        # Reject numbers, free prose and arbitrary text copied out of questions.
        words = terms(subject)
        if (
            not re.fullmatch(r"[a-z][a-z-]*(?: [a-z][a-z-]*)?", subject)
            or len(subject) > 48
            or not words
            or not words <= terms(passage.section + " " + passage.text)
        ):
            return
        token = secrets.token_urlsafe(24)
        self.items[token] = Topic(index.snapshot, passage.id, subject, now + self.ttl)
        if len(self.items) > self.capacity:
            self.items.popitem(last=False)
        part["followup"] = {"token": token, "subject": subject}

    def expand(self, index: Any, query: str, token: str | None, now: float) -> tuple[str, str]:
        from clausecheck.context import resolve

        self.expire(now)
        if token is None:
            return query, "fresh retrieval"
        item = self.items.get(token)
        if item is None or item.snapshot != index.snapshot or item.passage not in self.active:
            raise TopicExpired("The topic expired or its source changed. Ask the full question again.")
        p = self.active[item.passage]
        prior = {
            "status": "answered",
            "original": item.subject,
            "snapshot": item.snapshot,
            "citations": [{"text": p.text, "section": p.section}],
        }
        # Only insert the selected noun. The new query still goes through all evidence gates.
        return resolve(index, query, prior, "quote")


def compare_versions(current: Any, rows: list[dict]) -> list[dict]:
    """Only compare against older sample rows of the same document and section."""
    older = {
        r["version"]: r["text"]
        for r in rows
        if (r["source"], r["section"]) == (current.source, current.section)
        and r["version"] < current.version
    }
    result = []
    for version in sorted(older, reverse=True):
        a, b = older[version].split(), current.text.split()
        blocks = []
        for tag, i, j, x, y in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
            if tag == "equal":
                blocks.append({"kind": "same", "text": " ".join(a[i:j])})
            else:
                if i < j:
                    blocks.append({"kind": "removed", "text": " ".join(a[i:j])})
                if x < y:
                    blocks.append({"kind": "added", "text": " ".join(b[x:y])})
        result.append({"version": version, "changes": blocks})
    return result
