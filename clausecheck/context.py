"""Resolve an explicitly selected answer into a new search without copying policy values."""

import re
from typing import Any

from .evidence import subjects
from .planning import terms
from .search import Index


def resolve(idx: Index, q: str, prior: dict[str, Any] | None, mode: str) -> tuple[str, str]:
    """Context may contribute a subject, never an answer or a policy value."""
    if not prior or prior.get("snapshot") != idx.snapshot:
        return q, "fresh retrieval"
    if len(prior["citations"]) != 1 or prior.get("status") != "answered":
        return q, "multiple or absent prior subjects"
    source = prior["citations"][0]
    anchor = idx.planner.anchor(prior.get("interpreted") or prior["original"])
    if not anchor or not terms(anchor) & terms(source["text"] + " " + source["section"]):
        return q, "no unique subject"
    referent = re.compile(r"\b(?:it|that item|this item)\b", re.I)
    # FLAN is a constrained query planner here. It can identify an existing noun
    # phrase, never add a number, instruction, or policy value to a new question.
    pronoun = bool(referent.search(q))
    elliptical = bool(re.match(r"(?i)^(?:what about|how about|when|where|how long|can i|may i)\b", q))
    if not pronoun and (not elliptical or subjects(q) & idx.planner.vocab):
        return q, "fresh retrieval"
    agreed = False
    if mode == "local" and len(q.split()) <= 25:
        from .search import bounded_generate

        try:
            proposal, _ = bounded_generate(
                idx.models, "Which object or item is mentioned?", prior["original"], 2
            )
            proposed = proposal.strip(" .?").lower()
            cited = terms(source["section"] + " " + source["text"])
            if (
                re.fullmatch(r"[\w -]{2,48}", proposed)
                and proposed in prior["original"].casefold()
                and not re.search(r"\d", proposed)
                and terms(anchor) <= terms(proposed) <= cited
                and len(proposed.split()) <= 4
            ):
                agreed = True
                anchor = proposed
        except Exception:  # Failure of this optional planner leaves deterministic resolution available.
            agreed = False
    expanded = referent.sub(anchor, q) if pronoun else q.rstrip(" ?") + " for " + anchor + "?"
    if len(expanded) > 500:
        return q, "fresh retrieval"
    label = (
        "local FLAN subject proposal checked against your question and source"
        if agreed
        else "subject from your selected answer"
    )
    return expanded, label
