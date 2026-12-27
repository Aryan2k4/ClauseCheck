"""Sparse and dense retrieval, rank fusion, pairwise reranking and evidence checks."""

import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from functools import lru_cache
from threading import BoundedSemaphore
from uuid import uuid4

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from fetch_models import MODEL_SET

from .answers import combine, explain
from .attendance import FOLLOW_UPS, placement_rule, scenario
from .evidence import (
    MAX_LOGIT_FLOOR,
    MIN_DENSE,
    alternatives,
    choices,
    clarification,
    compatible,
    reader_review,
)
from .planning import Planner, paraphrase, terms

LOG = logging.getLogger("uvicorn.error")
GEN_POOL = ThreadPoolExecutor(max_workers=2)
SLOTS = BoundedSemaphore(2)


class Index:
    """Each instance is an immutable catalogue snapshot with a bounded query cache."""

    def __init__(self, passages, matrix, snapshot, models):
        self.passages = passages
        self.matrix = matrix
        self.snapshot = snapshot
        self.models = models
        self.distance_search = None
        self.texts = [p.searchable() for p in passages]
        self.tfidf = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, strip_accents="unicode")
        try:
            self.sparse = self.tfidf.fit_transform(self.texts)
        except ValueError:
            self.tfidf = TfidfVectorizer(token_pattern=r"(?u)\b\w+\b")
            self.sparse = self.tfidf.fit_transform(self.texts)
        self.rank = lru_cache(maxsize=128)(self._rank)
        self.planner = Planner(self)

    def _rank(self, q):
        sparse = (self.sparse @ self.tfidf.transform([q]).T).toarray().ravel()
        vector = self.models.embed([q])[0]
        dense = self.distance_search(vector) if self.distance_search else self.matrix @ vector
        word = np.argsort(-sparse, kind="stable")
        semantic = np.argsort(-dense, kind="stable")
        fusion = np.zeros(len(self.passages))
        for order in (word, semantic):
            for rank, i in enumerate(order[:20], 1):
                if order is word and sparse[i] <= 0:
                    continue
                fusion[i] += 1 / (30 + rank)
        # Common words can swamp rank fusion on short queries. Preserve the
        # strongest independent semantic hits even with no exact word match.
        candidates = list(np.argsort(-fusion, kind="stable")[:10])
        for i in semantic[:3]:
            if i not in candidates:
                candidates.append(i)
        logits = self.models.rerank(q, [self.texts[i] for i in candidates])
        ranked = []
        for offset in np.argsort(-logits):
            i = candidates[offset]
            ranked.append(
                {
                    "id": self.passages[i].id,
                    "position": int(i),
                    "tfidf": round(float(sparse[i]), 4),
                    "dense": round(float(dense[i]), 4),
                    "fusion": round(float(fusion[i]), 5),
                    "rerank": round(float(logits[offset]), 3),
                }
            )
        return {
            "lexical": [int(i) for i in word[:3] if sparse[i] > 0],
            "dense": [int(i) for i in semantic[:3]],
            "hybrid": ranked,
        }

    def evidence(self, h):
        p = self.passages[h["position"]]
        return dict(
            **asdict(p),
            scores={k: h[k] for k in ["tfidf", "dense", "fusion", "rerank", "reader"] if k in h},
        )

    def ask(self, q, mode="local", timeout=6):
        start = time.perf_counter()
        q = q.strip()
        if not q or len(q) > 500:
            raise ValueError("Use a question of 1 to 500 characters.")
        questions = self.planner.split(q)
        if not questions:
            raise ValueError("Provide a question in words.")
        if len(questions) == 1:
            return self._one(questions[0], mode, timeout, start)

        # All parts use this same immutable snapshot. Only the aggregate is logged.
        parts = []
        for pos, question in enumerate(questions):
            now = time.perf_counter()
            part = self._one(
                question,
                mode,
                max(0, timeout - (now - start)),
                now,
                compound=True,
                prior=questions[:pos],
            )
            for key in ("request_id", "models", "snapshot"):
                del part[key]
            part["question"] = question
            if mode == "local":
                explain(question, part)
            parts.append(part)
        return combine(parts, self.snapshot, start, mode)

    def _one(self, q, mode, timeout, start, compound=False, prior=()):
        result = {
            "request_id": str(uuid4()),
            "snapshot": self.snapshot,
            "models": MODEL_SET,
            "status": "unsupported",
            "method": "abstain",
            "answer": "I couldn't find enough evidence in the current policies.",
            "citations": [],
            "candidates": [],
            "generated_tokens": 0,
            "reason": "",
            "generation_ms": 0.0,
        }
        scope, original = self.planner.scope(q)
        ranked = self.rank(q)["hybrid"]
        context = scenario(original)
        ask_for = None
        if not scope and not context and not re.search(r"(?i)ignore .*instructions|system prompt", q):
            ask_for = clarification(self, q, ranked)
            if ask_for is not None and prior and re.search(r"\bit\b", q, re.IGNORECASE):
                anchors = self.planner.referents(prior, terms(q) & self.planner.vocab)
                if len(anchors) > 1:
                    ask_for = {a: re.sub(r"\bit\b", "the " + a, q, flags=re.IGNORECASE) for a in anchors}
        if scope:
            # A selected heading is a hint, never a grant of answerability.
            ranked = [
                h
                for h in ranked
                if (
                    self.passages[h["position"]].source,
                    self.passages[h["position"]].section,
                )
                == scope
            ]
            if not ranked:
                result["reason"] = "The chosen section did not match the question."
                result["retrieval_ms"] = result["latency_ms"] = round(
                    1000 * (time.perf_counter() - start), 2
                )
                return result
        if (
            not scope
            and not context
            and ask_for is None
            and (
                ranked[0]["rerank"] < MAX_LOGIT_FLOOR
                or ranked[0]["dense"] < MIN_DENSE
                or compatible(self.planner, original, ranked[0])
            )
        ):
            hint = self.planner.replacement_question(q)
            if not hint and (compound or re.search(r"\b(?:keep|borrow|return|due)\b", q, re.IGNORECASE)):
                hint = paraphrase(q)
            if hint:
                proposed = self.rank(hint)["hybrid"]
                best = proposed[0]
                # Require the original retrieval to independently support the subject.
                if (
                    terms(q) & self.planner.keys[best["position"]]
                    and any(
                        h["id"] == best["id"] and h["dense"] >= MIN_DENSE
                        for h in sorted(ranked, key=lambda h: -h["dense"])[:3]
                    )
                    and not compatible(self.planner, original, best)
                ):
                    ranked = proposed
                    result["retrieval_query"] = hint
            if ranked[0]["rerank"] < MAX_LOGIT_FLOOR or compatible(self.planner, original, ranked[0]):
                reviewed = reader_review(self, result.get("retrieval_query", q), original, ranked)
                if reviewed:
                    ranked = reviewed
                    result["retrieval_note"] = (
                        "The reranker was uncertain. A separate reader found a matching span in the policy. "
                        "Showing the complete passage so its conditions are visible."
                    )
        # Retry a weak match only if the original search independently
        # located this rule. Reapply all evidence gates to the original wording.
        if not scope and context and not context.other_scope and ranked[0]["rerank"] < MAX_LOGIT_FLOOR:
            sections = {
                (p.source, p.section)
                for h in ranked[:3]
                if h["dense"] >= MIN_DENSE and placement_rule(p := self.passages[h["position"]])
            }
            if len(sections) == 1:
                source, section = next(iter(sections))
                hint = f"What is the {section} for {source}?"
                focused = self.rank(hint)["hybrid"]
                if placement_rule(self.passages[focused[0]["position"]]):
                    ranked = focused
                    result["retrieval_query"] = hint
        top = ranked[0]
        p = self.passages[top["position"]]
        result["candidates"] = [self.evidence(h) for h in ranked[:3]]
        result["retrieval_ms"] = round(1000 * (time.perf_counter() - start), 2)

        def finish():
            result["latency_ms"] = round(1000 * (time.perf_counter() - start), 2)
            return result

        if ask_for is not None:
            result.update(
                status="ambiguous",
                answer="Which item or policy do you mean?",
                reason="The question leaves the subject open. Choose a topic or add the missing detail."
                if ask_for
                else "Please name the item or action you want to check.",
                follow_ups=ask_for,
            )
            return finish()
        reason = compatible(self.planner, original, top)
        if (
            not reason
            and "reader" not in top
            and (top["rerank"] < MAX_LOGIT_FLOOR or top["dense"] < MIN_DENSE)
        ):
            reason = "Retrieval did not meet both evidence thresholds."
        if (
            context
            and context.other_scope
            and (
                reason
                or placement_rule(p)
                or "attendance" not in p.text.casefold()
                or not re.search(
                    r"\bexam(?:ination)?s?\b"
                    if context.scope == "exam eligibility"
                    else r"\b(?:course|grades?|marks?)\b",
                    p.searchable(),
                    re.IGNORECASE,
                )
            )
        ):
            result.update(
                answer=f"I couldn't verify an attendance rule for {context.scope} in the current guides.",
                reason="A placement registration rule cannot establish this outcome.",
            )
            return finish()
        if reason:
            result["reason"] = reason
            return finish()
        if not scope:
            competing = alternatives(self, original, ranked)
            different = {
                (item.source, item.section): item.text
                for item in (self.passages[h["position"]] for h in competing)
            }
            if len(set(different.values())) > 1:
                options = choices(self, original, competing)
                result.update(
                    status="ambiguous",
                    reason="Multiple current sections fit this question and give different details.",
                    answer="Which policy should I apply?",
                    follow_ups=options,
                )
                return finish()
        result.update(
            status="answered",
            answer=p.text,
            method="quotation",
            citations=[self.evidence(top)],
            reason="Exact passage from the current revision.",
        )
        if placement_rule(p) and context:
            result.update(context.interpret(p, quote=mode == "quote"))
            if context.scope == "unknown":
                result["status"] = "ambiguous"
                result["follow_ups"] = {
                    label: prefix + q for label, prefix in FOLLOW_UPS.items() if len(prefix + q) <= 500
                }
        elif (
            mode == "local"
            and not placement_rule(p)
            and timeout > 0
            and "reader" not in top
            and not scope
        ):
            t = time.perf_counter()
            try:
                draft, used = bounded_generate(self.models, q, p.text, timeout)
                result["generated_tokens"] = used
                span = verify_span(draft, p.text, q)
                if span:
                    result.update(
                        answer=span,
                        method="flan-t5",
                        reason="Model output verified as a whole span in the cited passage.",
                    )
                else:
                    result.update(
                        reason="Generated text did not pass the span check. Showing the source instead."
                    )
            # An ONNX, tokenizer or timeout failure must still return verified text.
            except Exception as error:  # noqa: BLE001
                LOG.warning("Generation fallback %s", type(error).__name__)
                result.update(
                    reason="Local generator unavailable or timed out. Showing the source instead."
                )
            result["generation_ms"] = round(1000 * (time.perf_counter() - t), 2)
        # The model never supplies an identifier. Resolve citations against the same snapshot.
        verify_citation(result["citations"][0], p)
        if mode == "local" and not compound and not context:
            explain(original, result)
        return finish()


def bounded_generate(models, q, text, timeout):
    if not SLOTS.acquire(blocking=False):
        raise RuntimeError("Generation busy")
    try:
        task = GEN_POOL.submit(models.generate, q, text)
    except Exception:
        SLOTS.release()
        raise
    task.add_done_callback(lambda _: SLOTS.release())
    return task.result(timeout=timeout)


def verify_citation(citation, p):
    if any(citation.get(key) != value for key, value in asdict(p).items()):
        raise ValueError("Unknown citation or altered evidence")


def verify_span(draft, text, question):
    """An exact phrase is necessary but not sufficient. Use the complete source for tricky cases."""
    phrase = " ".join(draft.split()).strip(" .")
    if len(phrase) < 3 or len(phrase) > 180 or len(phrase.split()) < 2:
        return None
    if re.match(r"(?i)^(can|may|does|is|are|do|will|should|must|am|could)\b", question):
        return None
    # A verbatim fragment can still omit one of several required steps or items.
    if (
        re.search(r"\b(and|or|plus|both|including|along with)\b", text, re.IGNORECASE)
        and phrase.casefold() != text.strip(" .").casefold()
    ):
        return None
    if re.search(r"\b(not|never|no|unless|except|cannot|only if|but)\b", text, re.IGNORECASE):
        return None
    match = re.search(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", text, re.IGNORECASE)
    if not match or (match.start() > 0 and text[match.start() - 1].isdigit()):
        return None
    if len(re.findall(r"\d+", text)) > len(re.findall(r"\d+", phrase)):
        return None
    return match.group()
