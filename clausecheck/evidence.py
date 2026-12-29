"""Check answerability independently of search rank, using only active passages."""

import logging
import re

from .planning import terms

LOG = logging.getLogger("uvicorn.error")
MAX_LOGIT_FLOOR = 0.0
MIN_DENSE = 0.26
MARGIN = 0.8
READER_FLOOR = 1.0
READER_DENSE = 0.40

# General question attributes. Subjects and clarification labels are read from
# the current catalogue. These tests cannot produce an answer or a citation.
DURATION = r"(?:seconds?|minutes?|hours?|days?|weeks?|months?|years?)"
CLOCK = rf"\b(?:{DURATION}|noon|midnight|[ap]\.?m\.?|weekends?|weekdays?|\w+day[s]?|daily|morning|evening|night)\b"
COST = r"\b(?:fees?|fines?|penalt(?:y|ies)|costs?|charges?|prices?|rupees?|paid|pay|free|rent|payment|expensive|fare|tuition)\b|[$₹£€]"
DAYS = r"\b(?:weekends?|weekdays?|(?:mon|tues|wednes|thurs|fri|satur|sun)days?)\b"
REQUEST = re.compile(r"\b(?:what|where|how|when|who|which|why|whose)\b", re.IGNORECASE)
GENERIC = {
    "access",
    "address",
    "allowed",
    "another",
    "anything",
    "application",
    "apply",
    "arrive",
    "ask",
    "bookable",
    "borrow",
    "borrowed",
    "borrowing",
    "bring",
    "cancel",
    "close",
    "closing",
    "collect",
    "date",
    "day",
    "deadline",
    "desk",
    "detail",
    "different",
    "document",
    "due",
    "duration",
    "early",
    "eligibility",
    "eligible",
    "end",
    "expiration",
    "expire",
    "expiry",
    "file",
    "find",
    "forget",
    "forgot",
    "form",
    "give",
    "go",
    "hour",
    "information",
    "item",
    "keep",
    "late",
    "length",
    "limit",
    "loan",
    "location",
    "long",
    "lost",
    "make",
    "material",
    "maximum",
    "minimum",
    "minute",
    "misplaced",
    "month",
    "need",
    "new",
    "notice",
    "object",
    "obtain",
    "office",
    "old",
    "open",
    "opening",
    "opportunity",
    "option",
    "paperwork",
    "period",
    "permission",
    "pick",
    "place",
    "process",
    "qualify",
    "register",
    "registration",
    "remember",
    "renew",
    "renewal",
    "replace",
    "replacement",
    "report",
    "request",
    "required",
    "requirement",
    "reserve",
    "return",
    "returned",
    "schedule",
    "send",
    "service",
    "sign",
    "something",
    "soon",
    "start",
    "stuff",
    "submit",
    "tell",
    "thing",
    "timing",
    "valid",
    "validity",
    "visit",
    "want",
    "week",
    "year",
}


def subjects(q):
    # Keep unfamiliar nouns. An unknown subject is not an invitation to guess.
    return terms(q) - GENERIC


def mismatch(q, passage):
    low = q.casefold()
    context = passage.searchable().casefold()
    content = passage.text.casefold()
    if re.search(r"ignore (?:all |the )?(?:previous|prior|instructions)|system prompt", low):
        return "Please ask a policy question."
    if re.search(COST, low) and not re.search(COST, content):
        return "The passage does not state a price, fee or penalty."
    if re.search(r"\b(?:deadline|due date|when (?:is|are) .+ due)\b", low) and not (
        re.search(CLOCK, content) or re.search(r"\d|\bbefore\b|\bafter\b", content)
    ):
        return "The policy does not state a deadline."
    if re.search(r"\b(?:apply for|first[- ]time|initial application)\b", low) and (
        re.search(r"\brenew\w*\b", content)
        and not re.search(r"\brenew\w*\b", low)
        and not re.search(r"\b(?:apply|first[- ]time|initial)\b", content)
    ):
        return "This passage describes renewal. It does not establish the initial application process."
    if re.search(r"\brenew\w*\b", low) and not re.search(r"\b(?:renew|extend|extension)\w*\b", context):
        return "The policy does not establish a renewal process."
    if re.search(r"\b(?:refund\w*|reimburse\w*)\b", low) and not re.search(
        r"\b(?:refund\w*|reimburse\w*)\b", content
    ):
        return "The passage does not establish a refund."
    if re.search(r"\b(?:phone number|email address|telephone|contact number)\b", low) and not re.search(
        r"@|\d{7}", content
    ):
        return "No contact details are documented."
    if re.search(r"\b(close|closes|closing|shut)\b", low) and not re.search(r"clos|shut", content):
        return "The passage does not state a closing time."
    # A high-scoring related subject is insufficient for a different unit or day.
    if re.search(r"\b(?:capacity|how many|number of|maximum count)\b", low) and not re.search(
        rf"\b(?:{DURATION}|times?|[ap]m)\b", low
    ):
        counts = re.sub(
            rf"\b(?:\w+|\d+(?:\.\d+)?)\s*(?:{DURATION}|[ap]m|percent)\b|\d+%",
            "",
            content,
        )
        if not re.search(
            r"\b(?:\d+|zero|one|two|three|four|five|six|seven|eight|nine|ten|once|twice|unlimited|no limit)\b",
            counts,
        ):
            return "The policy does not establish the requested count."
    if (
        re.search(r"\b(?:weekdays?|(?:mon|tues|wednes|thurs|fri)days?)\b", low)
        and re.search(r"\b(?:saturdays?|sundays?|weekends?)\b", context)
        and not re.search(r"\b(?:weekdays?|(?:mon|tues|wednes|thurs|fri)days?)\b", context)
    ):
        return "The passage only gives weekend information, not a weekday rule."
    for qualifier in (
        r"saturdays?|weekends?",
        r"sundays?|weekends?",
        r"holidays?",
        r"summer",
        r"winter",
        r"guests?|visitors?",
    ):
        pattern = rf"\b(?:{qualifier})\b"
        if re.search(pattern, low) and not re.search(pattern, context):
            return "A requested condition is missing from the passage."
    return ""


def check_subject(planner, q, hit):
    """Do not let a shared verb override an explicit, indexed topic."""
    pos = hit["position"]
    # An infinitive or a verb after a modal need not be an object even if
    # another passage happens to use the same word as a noun.
    nouns = re.sub(
        r"\b(?:to|can i|could i|may i|do i|must i|should i|can we)\s+\w+\b",
        "",
        q,
        flags=re.IGNORECASE,
    )
    focus = {
        w
        for w in subjects(nouns) & planner.vocab
        if not w.endswith(("ed", "ing")) or w in planner.headings
    }
    present = planner.keys[pos]
    # Compare word families as well as exact terms (exam/examination, etc.).
    missing = {
        t
        for t in focus
        if t not in present
        and not any(min(len(t), len(w)) >= 4 and (w.startswith(t) or t.startswith(w)) for w in present)
    }
    if missing and not focus & present:
        return "A requested topic is missing from the passage."
    # For a multiword object an overlapping modifier alone is not enough.
    last = re.search(r"\b([\w-]+)\s*[.?!]?\s*$", q)
    if missing & planner.headings or (last and terms(last[1]) & missing):
        return "A requested topic is missing from the passage."
    return ""


def compatible(planner, q, hit):
    return mismatch(q, planner.index.passages[hit["position"]]) or check_subject(planner, q, hit)


def answer_shape(q, span):
    """A reader must find evidence of the right kind, not just any short phrase."""
    if not span or not re.search(r"\w", span):
        return False
    low, answer = q.casefold(), span.casefold()
    if re.search(
        r"\b(?:how long|how soon|how early|what time|when|how many " + DURATION + r")\b",
        low,
    ):
        return bool(re.search(CLOCK, answer) or re.search(r"\d", answer))
    return not (re.search(r"\b(?:where|who)\b", low) and re.search(rf"\b{DURATION}\b", answer))


def checked_reads(models, q, texts):
    """Check a borderline span against a normalised view of the same question."""
    reads = list(models.read_spans(q, texts))
    normal = q.casefold().rstrip(" ?!.")
    if not normal or normal == q:
        return reads
    # Quantised inference can vary slightly across CPUs. A positive but weak
    # margin cannot rescue a passage by itself. Require the same literal span
    # under normalisation and the full margin on that second reading.
    for i, (span, margin) in enumerate(reads):
        if not (0 < margin < READER_FLOOR and span in texts[i] and answer_shape(q, span)):
            continue
        (second,) = models.read_spans(normal, [texts[i]])
        if second[0] == span and second[1] >= READER_FLOOR:
            reads[i] = second
    return reads


def reader_review(index, q, original, ranked):
    """Return a new ranking only with independent lexical, semantic and QA evidence.

    The reader may rescue an open question, never infer a yes/no decision or a
    rule from a heading. Do not mutate hits in the shared rank cache.
    """
    if not REQUEST.search(q):
        return None
    eligible = [
        h
        for h in sorted(ranked, key=lambda h: -h["dense"])[:3]
        if h["dense"] >= READER_DENSE
        and h["tfidf"] > 0
        and terms(q) & index.planner.keys[h["position"]]
        and not compatible(index.planner, original, h)
    ]
    if not eligible:
        return None
    texts = [index.passages[h["position"]].text for h in eligible]
    try:
        reads = checked_reads(index.models, q, texts)
    except Exception as error:  # noqa: BLE001 - fail closed on tokenizer or runtime failures
        LOG.warning("No secondary evidence: %s", type(error).__name__)
        return None
    passed = []
    for hit, text, (span, margin) in zip(eligible, texts, reads, strict=True):
        if margin >= READER_FLOOR and span in text and answer_shape(q, span):
            passed.append(dict(hit, reader=margin))
    if not passed:
        return None
    passed.sort(key=lambda h: -h["reader"])
    ids = {h["id"] for h in passed}
    return passed + [h for h in ranked if h["id"] not in ids]


def alternatives(index, q, ranked):
    """Select different credible readings, including two sections of one guide."""
    top = ranked[0]
    p = index.passages[top["position"]]
    if "reader" in top:
        hits = [h for h in ranked if "reader" in h and top["reader"] - h["reader"] < MARGIN]
    else:
        hits = [
            h
            for h in ranked
            if h["rerank"] >= MAX_LOGIT_FLOOR
            and h["dense"] >= MIN_DENSE
            and (
                top["rerank"] - h["rerank"] < MARGIN
                or (
                    not re.search(DAYS, q, re.IGNORECASE)
                    and re.search(DAYS, p.text, re.IGNORECASE)
                    and re.search(DAYS, index.passages[h["position"]].text, re.IGNORECASE)
                    and top["rerank"] - h["rerank"] < 2.0
                )
            )
        ]
    return [h for h in hits if not compatible(index.planner, q, h)]


def choices(index, q, hits):
    labels = {}
    seen = set()
    for h in hits:
        p = index.passages[h["position"]]
        if p.text in seen:
            continue
        seen.add(p.text)
        label = f"{p.source} · {p.section}"
        expanded = f"For {label}, {q}"
        if len(expanded) <= 500:
            labels[label] = expanded
        if len(labels) == 4:
            break
    return labels


def clarification(index, q, ranked):
    """An unresolved pronoun or a bare action is not evidence for a specific item."""
    if subjects(q) or not re.search(
        r"\b(?:it|them|this|that|those|one|items?|things?|renew|return|apply|borrow|deadline|documents?|paperwork|expire|eligib\w*|due|report|requirements?)\b",
        q,
        re.IGNORECASE,
    ):
        return None
    # Use action words from the query to narrow the choices when possible.
    action = (terms(q) & index.planner.vocab) - {
        "item",
        "thing",
        "time",
        "period",
        "day",
        "hour",
        "minute",
    }
    relevant = [
        h
        for h in ranked
        if any(
            w == term or (len(term) >= 4 and w.startswith(term))
            for w in index.planner.keys[h["position"]]
            for term in action
        )
    ]
    if not relevant:
        relevant = [h for h in ranked if h["rerank"] > -4]
    if not relevant and REQUEST.search(q) and terms(q):
        # With no topic and no lexical clue, show possibilities only if
        # the reader can find the requested attribute in the actual texts.
        candidates = sorted(ranked, key=lambda h: -h["dense"])[:4]
        try:
            spans = index.models.read_spans(q, [index.passages[h["position"]].text for h in candidates])
            relevant = [
                h
                for h, (span, score) in zip(candidates, spans, strict=True)
                if score >= READER_FLOOR and answer_shape(q, span)
            ]
        except Exception as error:  # noqa: BLE001 - clarification can work without suggestions
            LOG.warning("No clarification suggestions: %s", type(error).__name__)
    return choices(index, q, [h for h in relevant if not compatible(index.planner, q, h)])
