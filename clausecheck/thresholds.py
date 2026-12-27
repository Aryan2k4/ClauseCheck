"""Conservative single-unit comparisons. Read the operator, unit and value from evidence."""

import operator
import re
from collections.abc import Callable
from decimal import Decimal

RELATIONS: dict[str, Callable[[Decimal, Decimal], bool]] = {
    "at least": operator.ge,
    "a minimum of": operator.ge,
    "no more than": operator.le,
    "at most": operator.le,
    "a maximum of": operator.le,
    "more than": operator.gt,
    "less than": operator.lt,
    "fewer than": operator.lt,
}
VALUE = r"(?<![\d.+/-])(\d{1,8}(?:[.]\d{1,6})?)(?![\d.]|\w)"
RULE = re.compile(
    r"\b(" + "|".join(RELATIONS) + r")\s+" + VALUE + r"\s+(?:completed )?([a-zA-Z]+)\b", re.I
)
UNCERTAIN = re.compile(
    r"\b(?:except\w*|unless|waiv\w*|conditional\w*|exempt\w*|or|and|if|not|never|between|approximately|around|about|nearly|almost|barely|roughly|per|plus|minus)\b|[-+/<>~]",
    re.I,
)


def comparison(q: str, text: str) -> str:
    """No general eligibility verdict. Require an unqualified numeral with the same count noun."""
    text = " ".join(text.lower().split())
    q = q.lower()
    rule = RULE.search(text)
    if not rule or UNCERTAIN.search(text) or UNCERTAIN.search(q):
        return ""
    if len(re.findall(r"\d+(?:\.\d+)?", text)) != 1 or len(re.findall(r"\d+(?:\.\d+)?", q)) != 1:
        return ""
    relation, limit, noun = rule.groups()
    if noun in {
        "day",
        "days",
        "hours",
        "hour",
        "min",
        "minutes",
        "minute",
        "weeks",
        "week",
        "am",
        "pm",
        "in",
        "of",
        "for",
        "to",
        "percent",
    }:
        return ""
    if any(phrase in q for phrase in RELATIONS) or re.search(
        r"\b(?:above|below|under|over|up to|missing|short|remaining|need)\b", q
    ):
        return ""
    # Restrict to an observed, completed count rather than a hypothetical future addition.
    unit = re.escape(noun.removesuffix("s")) + r"s?"
    match = re.search(
        r"\b(?:have|earned|completed|hold|with|carrying|bringing|bring|submit|submitted)\s+"
        + VALUE
        + r"\s+(?:completed )?"
        + unit
        + r"\b",
        q,
    )
    if not match:
        return ""
    observed = match[1]
    verdict = "meets" if RELATIONS[relation](Decimal(observed), Decimal(limit)) else "does not meet"
    return f"The count of {observed} {verdict} the condition of {relation} {limit} {noun}. This checks only that condition."
