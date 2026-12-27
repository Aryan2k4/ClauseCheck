"""Aggregate independent decisions. Only explicit citations support a claim."""

import re
import time
from decimal import Decimal
from uuid import uuid4

from fetch_models import MODEL_SET

from .thresholds import comparison as numeric_comparison

# Restrict calculations to explicit windows. Never infer a fee, grace period,
# waiver, calendar date, or a consequence from a return deadline.
DURATION = re.compile(r"\bwithin (\d{1,7}(?:\.\d{1,4})?) (days?|hours?|minutes?)\b", re.IGNORECASE)
ELAPSED = re.compile(
    r"(?<![\d.-])(\d+(?:\.\d+)?)\s*(days?|hours?|minutes?)\s+(?:ago|already|back|after|later)\b|\b(?:after|for|in)\s+(\d+(?:\.\d+)?)\s*(days?|hours?|minutes?)\b",
    re.IGNORECASE,
)
FACTOR = {"day": 1440, "hour": 60, "minute": 1}


def window(text):
    hit = DURATION.search(text)
    if (
        hit
        and len(DURATION.findall(text)) == 1
        and not re.search(
            r"\b(?:unless|except|provided|only if|extension|not|never)\b",
            text,
            re.IGNORECASE,
        )
    ):
        return Decimal(hit[1]), hit[2].lower().rstrip("s")
    return None


def number(n):
    return format(n.normalize(), "f")


def amount(n, unit):
    return f"{number(n)} {unit}" + ("" if n == 1 else "s")


CLOCK = re.compile(r"\b(1[0-2]|0?[1-9])(?::([0-5]\d))?\s*([ap])\.?m\.?\b", re.IGNORECASE)
WEEKEND = re.compile(r"\b(?:saturdays?|sundays?|weekends?)\b", re.IGNORECASE)


def minutes(match):
    return (int(match[1]) % 12 + (12 if match[3].lower() == "p" else 0)) * 60 + int(match[2] or 0)


def time_check(q, text):
    """Check only a fully specified interval, including windows across midnight."""
    asked = list(CLOCK.finditer(q))
    times = list(CLOCK.finditer(text))
    if (
        len(asked) != 1
        or len(times) != 2
        or not re.search(r"\b(?:between|from|opens at)\b", text, re.IGNORECASE)
    ):
        return ""
    scope = ""
    if re.search(r"\bweekdays?\b", text, re.IGNORECASE):
        if WEEKEND.search(q):
            return ""
        scope = " on a weekday"
    if "saturday" in text.lower():
        if "saturday" not in q.lower():
            return ""
        scope = " on Saturday"
    first, last = map(minutes, times)
    value = minutes(asked[0])
    if value in {first, last} or first == last:
        return ""
    inside = first < value < last if first < last else value > first or value < last
    return f"{asked[0].group().strip()}{scope} falls {'inside' if inside else 'outside'} the stated {times[0].group()} to {times[1].group()} window."


def notice_check(q, text):
    """Check an explicit minimum notice against one stated lead time."""
    if re.search(r"\b(?:unless|except|provided|not|never|waiv\w*)\b", text, re.IGNORECASE):
        return ""
    unit = r"(\d{1,5}(?:\.\d{1,3})?)\s+(minutes?|hours?|days?)"
    required = re.findall(r"\bat least " + unit + r"\s+(?:in advance|before|of notice)", text.casefold())
    given = re.findall(
        r"(?<![\d.-])" + unit + r"\s+(?:in advance|before|early|of notice|ahead)",
        q.casefold(),
    )
    if len(required) != 1 or len(given) != 1 or len(re.findall(r"\d+(?:\.\d+)?", q)) != 1:
        return ""

    def read(pair):
        value, unit = pair
        short = unit.rstrip("s")
        return Decimal(value) * FACTOR[short], amount(Decimal(value), short)

    minimum, label = read(required[0])
    actual, stated = read(given[0])
    verdict = "meets" if actual >= minimum else "falls short of"
    return f"Giving {stated} of notice {verdict} the stated minimum of {label}."


def checkout(q, text, found):
    """Signed difference in minutes, only for a single explicit duration."""
    if re.search(
        r"\b(?:about|almost|roughly|nearly|under|over|less than|more than|between)\b",
        q,
        re.IGNORECASE,
    ):
        return None
    elapsed = ELAPSED.search(q)
    if (
        found
        and elapsed
        and len(ELAPSED.findall(q)) == 1
        and re.search(r"\breturn\w*\b", text, re.IGNORECASE)
        and not re.search(
            r"\b(?:of|after|following|from)\b",
            text.split("within")[-1].split(". ")[0],
            re.IGNORECASE,
        )
        and re.search(
            r"\b(?:borrow\w*|keep|kept|loan\w*|return\w*|checked out|had)\b",
            q,
            re.IGNORECASE,
        )
    ):
        bound, unit = found
        qty = Decimal(elapsed[1] or elapsed[3])
        given = (elapsed[2] or elapsed[4]).lower().rstrip("s")
        diff = qty * FACTOR[given] - bound * FACTOR[unit]
        return qty, given, diff, min((given, unit), key=FACTOR.__getitem__)
    return None


def explain(q, part):
    """Give an application of the rule, or state exactly what the evidence covers."""
    if part["status"] == "unsupported":
        if "threshold" in part["reason"] or "missing" in part["reason"]:
            part["reason"] = (
                "The closest passages don’t establish this detail. No rule from another part was used to fill the gap."
            )
        return
    if part["method"] in {"calculation", "abstain"}:
        return
    c = part["citations"][0]
    text = c["text"]
    compared = numeric_comparison(q, text)
    if compared:
        part.update(method="calculation", answer=text, reason=compared)
        return
    found = window(text)
    schedule = time_check(q, text)
    notice = notice_check(q, text)
    # An extract like "a lost student ID" is a span but not an answer to a
    # procedural question. Keep the action, channel and conditions together.
    if part["method"] == "flan-t5" and (
        len(text.split(". ")) > 1
        or not re.search(r"\d", part["answer"])
        or re.search(r"\b(?:without|missing|only)\b", q, re.IGNORECASE)
    ):
        part.update(method="quotation", answer=text)
    timing = checkout(q, text, found)
    if timing:
        bound, unit = found
        qty, given, diff, scale = timing
        distance = amount(abs(diff) / FACTOR[scale], scale)
        relation = (
            "at the end of the return window"
            if not diff
            else distance + (" past the deadline" if diff > 0 else " before the deadline")
        )
        part["reason"] = (
            f"Counting {amount(qty, given)} from checkout puts you {relation} under the {number(bound)}-{unit} return rule."
        )
    elif schedule:
        part["reason"] = schedule
    elif notice:
        part["reason"] = notice
    elif found and (
        match := re.search(r"\bhow many (weeks?|hours?|days?|minutes?)\b", q, re.IGNORECASE)
    ):
        measure = match[1].lower().rstrip("s")
        value, unit = found
        units = {**FACTOR, "week": 10080}
        converted = value * units[unit] / units[measure]
        if measure != unit and converted == converted.quantize(Decimal("0.01")):
            part["reason"] = (
                f"The stated window of {amount(value, unit)} equals {amount(converted, measure)}."
            )
        else:
            part["reason"] = f"The policy gives a window of {amount(value, unit)}."
    elif (
        re.search(r"\b(?:without|only|missing|don’t have|don't have)\b", q, re.IGNORECASE)
        and re.search(r"\b(?:bring|need|required|must|present)\b", text, re.IGNORECASE)
        and re.search(r"\b(?:ID|card|document|passport)\b", text, re.IGNORECASE)
        and not re.search(
            r"\b(?:except|unless|alternative|instead|or|may also)\b",
            text,
            re.IGNORECASE,
        )
    ):
        part["reason"] = (
            "The rule requires the listed documents together. It gives no substitute for a missing item."
            if " and " in text
            else "The rule requires the listed document. It gives no substitute for a missing item."
        )
    elif found and re.search(r"\breturn\w*\b", text, re.IGNORECASE):
        part["reason"] = f"Use {amount(*found)} as the maximum return period for this item."
    elif part["method"] == "flan-t5":
        part["reason"] = (
            f"The limit applies to {c['section'].lower()}."
            if found
            else f"From the {c['section'].lower()} section of {c['source']}."
        )
    elif re.search(r"\b(?:bring|submit)\b[^.]+\band\b", text, re.IGNORECASE) and not re.search(
        r"\b(?:or|unless|not|alternatively)\b", text, re.IGNORECASE
    ):
        part["reason"] = "The rule lists the requirements together. Check that you have each item."
    elif len(text.split(". ")) > 1 or " and " in text.lower():
        part["reason"] = f"See all conditions under {c['section'].lower()} in {c['source']}."
    else:
        part["reason"] = f"This is the current rule for {c['section'].lower()} in {c['source']}."


def requirements(text):
    """Find explicit objects of requirement verbs, retaining the source wording."""
    if re.search(r"\b(?:not|unless|except|instead|or|may|optional|if)\b", text, re.IGNORECASE):
        return
    for match in re.finditer(
        r"\b(?:bring|present|show|submit|provide|require|need)\s+([^.!?;]+)",
        text,
        re.IGNORECASE,
    ):
        objects = re.split(
            r"\s+(?:to|at|for|by|before|after|within|when|with|through|on)\s+",
            match[1],
            maxsplit=1,
            flags=re.IGNORECASE,
        )[0]
        for obj in re.split(r",\s*|\s+and\s+", objects):
            noun = re.sub(
                r"^(?:(?:and|a|an|the|your|valid|recent|current|latest)\s+)+",
                "",
                obj.strip(),
                flags=re.IGNORECASE,
            )
            if 1 <= len(noun.split()) <= 5 and noun and not re.search(r"\d|%", noun):
                yield noun


def common_requirements(parts):
    groups: dict[str, tuple[str, dict[str, str]]] = {}
    for i, part in enumerate(parts, 1):
        if part["status"] != "answered":
            continue
        c = part["citations"][0]
        for item in requirements(c["text"]):
            label, refs = groups.setdefault(item.casefold(), (item, {}))
            refs.setdefault(c["id"], str(i))
    statements = []
    for label, refs in groups.values():
        if len(refs) >= 2:
            ids = list(refs.values())
            subject = ", ".join(ids[:-1]) + " and " + ids[-1]
            statements.append(f"Parts {subject} list “{label}” as a requirement.")
    return " ".join(statements)


def comparison(parts):
    """Compare like-for-like return periods. Do not assume an actual checkout date."""
    limits: list[tuple[Decimal, int, str, str]] = []
    for i, part in enumerate(parts, 1):
        if part["status"] != "answered":
            continue
        c = part["citations"][0]
        result = window(c["text"])
        if (
            result
            and re.search(r"\breturn\w*\b", c["text"], re.IGNORECASE)
            and c["id"] not in {row[2] for row in limits}
        ):
            bound, unit = result
            limits.append((bound * FACTOR[unit], i, c["id"], amount(bound, unit)))
    if len(limits) < 2:
        return common_requirements(parts)
    offsets = []
    for _, i, _, duration in limits:
        part = parts[i - 1]
        text = part["citations"][0]["text"]
        timing = checkout(part["question"], text, window(text))
        if timing:
            _, _, diff, scale = timing
            remaining = amount(abs(diff) / FACTOR[scale], scale)
            state = (
                remaining + " overdue" if diff > 0 else remaining + " left" if diff < 0 else "due now"
            )
            offsets.append((-diff, i, f"Part {i} ({duration}, {state})"))
    if len(offsets) == len(limits):
        return "By return deadline, earliest first. " + " · ".join(row[2] for row in sorted(offsets))
    limits.sort()
    detail = " · ".join(f"Part {i} ({duration})" for _, i, _, duration in limits)
    if any(ELAPSED.search(p["question"]) for p in parts):
        return "Return periods, shortest to longest. " + detail
    if limits[0][0] == limits[-1][0]:
        return "The return periods are the same. " + detail
    return "If you borrowed them together, the deadlines fall in this order. " + detail


def unique(parts, field):
    seen: dict[str, dict] = {}
    for part in parts:
        for item in part[field]:
            seen.setdefault(item["id"], item)
    return list(seen.values())


def combine(parts, snapshot, start, mode):
    total = len(parts)
    answered = sum(p["status"] == "answered" for p in parts)
    ambiguous = sum(p["status"] == "ambiguous" for p in parts)
    status = (
        "answered"
        if answered == total
        else "partial"
        if answered
        else "ambiguous"
        if ambiguous
        else "unsupported"
    )
    lines = []
    for i, part in enumerate(parts, 1):
        sources = " ".join(
            f"[{c['source']} / {c['section']} · v{c['version']}, p. {c['page']}]"
            for c in part["citations"]
        )
        body = f"{i}. {part['question']}\n{part['answer']}"
        if mode == "local":
            body += "\n" + part["reason"]
        lines.append((body + " " + sources).rstrip())
    note = comparison(parts) if mode == "local" else ""
    if note:
        lines.append(note)
    counts = [f"{answered} of {total} answered"]
    if ambiguous:
        counts.append(f"{ambiguous} awaiting clarification")
    if total - answered - ambiguous:
        counts.append(f"{total - answered - ambiguous} without evidence")
    return {
        "request_id": str(uuid4()),
        "snapshot": snapshot,
        "models": MODEL_SET,
        "status": status,
        "method": "multi",
        "answer": "\n\n".join(lines),
        "reason": " · ".join(counts),
        "comparison": note,
        "parts": parts,
        "citations": unique(parts, "citations"),
        "candidates": unique(parts, "candidates"),
        "generation_ms": round(sum(p["generation_ms"] for p in parts), 2),
        "retrieval_ms": round(sum(p["retrieval_ms"] for p in parts), 2),
        "generated_tokens": sum(p["generated_tokens"] for p in parts),
        "latency_ms": round((time.perf_counter() - start) * 1000, 2),
    }
