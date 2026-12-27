"""Resolve attendance scenarios without treating grades as attendance or deciding exam eligibility."""

import re
from dataclasses import dataclass
from decimal import Decimal

FOLLOW_UPS = {
    "Campus placements": "For campus placement registration, ",
    "Exam eligibility": "For exam eligibility, ",
    "Course grades": "For my course grade, ",
}

# Parse a value adjacent to "attendance" in either order. Other numbers
# (for example 92% in an assignment) must not enter this comparison.
NUMBER = r"(?P<value>\d{1,3}(?:\.\d+)?)(?![\w]|\.\d)"
UNIT = r"(?:\s*(?:%|per\s*cent\b))?"
MODIFIER = (
    r"(?P<modifier>(?:just |slightly )?(?:under|below|over|above)|less than|"
    r"more than|almost|nearly|around|about|roughly|close to|at least|exactly)"
)
BEFORE = re.compile(rf"(?<![\w.+/-])(?:{MODIFIER}\s+)?{NUMBER}{UNIT}\s+(?:class\s+)?attendance\b")
AFTER = re.compile(
    rf"\battendance(?:\s+(?:percentage|rate))?\s*(?:is|of|at|was|:|=)?\s*(?:only |currently )?"
    rf"(?:{MODIFIER}\s+)?{NUMBER}{UNIT}"
)
# Eligibility calculation applies only to an explicit, unconditional
# minimum percentage and one identifiable registration context.
RULE = re.compile(
    r"\b(?:at least|(?:a )?minimum(?: of)?|no less than)\s+(\d{1,3}(?:\.\d+)?)\s*%\s+(?:class\s+)?attendance\b",
    re.IGNORECASE,
)


def stated_minimum(text):
    rules = list(RULE.finditer(text))
    if len(rules) != 1 or not re.search(r"\bregistr(?:ation|ar)|\bregister", text, re.I):
        return None
    if re.search(
        r"\b(?:unless|except\w*|waiv\w*|if|or|but|exempt\w*|only|alternative\w*|not|may|grade\w*|mark\w*|score\w*|and|conditional\w*)\b",
        text,
        re.I,
    ):
        return None
    if len(re.findall(r"\d+(?:\.\d+)?", text)) != 1:
        return None
    return rules[0]


GRADES = re.compile(r"\b(?:grades?|assignments?|marks?|gpa|cgpa|scores?)\b")


def placement_rule(p):
    return bool(
        re.search(r"\battendance\b", p.text, re.IGNORECASE)
        and re.search(r"\bplacements?\b", p.text, re.IGNORECASE)
    )


@dataclass(frozen=True)
class Attendance:
    scope: str
    grades: bool
    reading: tuple[Decimal, str] | None

    @property
    def other_scope(self):
        return self.scope in ("exam eligibility", "course grades")

    def interpret(self, passage, quote):
        """Keep quoted evidence separate from the comparison and its limits."""
        rule = stated_minimum(passage.text)
        answer = passage.text
        method = "quotation"
        notes = []
        if rule and not quote and (self.reading or self.grades):
            minimum = Decimal(rule[1])
            if 0 < minimum <= 100:
                answer = self.compare(minimum)
                method = "calculation"
        if self.grades and rule:
            notes.append("The handbook’s attendance rule lists no exception for good grades.")
        if self.scope == "unknown":
            notes.append("Exam eligibility and course grades are separate questions.")
        elif self.scope == "multiple":
            notes.append("This placement rule cannot determine exam eligibility or course grades.")
        if not notes:
            notes.append(
                "Only the attendance requirement is checked here."
                if method == "calculation"
                else "Exact passage from the current revision."
            )
        return {"answer": answer, "method": method, "reason": " ".join(notes)}

    def compare(self, minimum):
        prefix = (
            "If you mean campus placements, " if self.scope == "unknown" else "For campus placements, "
        )
        threshold = f"{minimum:f}%"
        rule = f"you need at least {threshold} attendance to register."
        if self.reading is None:
            return (
                prefix
                + rule
                + " Check your exact attendance percentage before comparing it with the minimum."
            )
        value, relation = self.reading
        number = f"{value:f}%"
        if relation == "exact":
            verb = "meets" if value >= minimum else "falls below"
            return prefix + f"{number} {verb} the {threshold} attendance minimum at registration."
        if relation == "below" and 0 < value <= minimum:
            return (
                prefix
                + f"attendance just below {number} falls short. You need at least {threshold} when you register."
            )
        if relation == "above" and value >= minimum:
            return prefix + rule + f" Attendance above {number} meets that requirement."
        if relation == "at least" and value >= minimum:
            return prefix + rule + f" At least {number} meets that requirement."
        return (
            prefix
            + rule
            + f" Check the exact percentage. Anything below {threshold} falls short, and {threshold} itself meets the minimum."
        )


def reading(q):
    matches = [*BEFORE.finditer(q), *AFTER.finditer(q)]
    if len(matches) != 1:
        return None
    m = matches[0]
    left, right = q[: m.start()], q[m.end() :]
    # Reject negations, lists, fractions and counts. A repeated negated
    # endpoint in "almost 75 but not 75" is not a second observation.
    if re.search(r"(?:\bnot|\bno|\bbetween|\bor|[<>~]|\d\s*[-/])\s*$", left):
        return None
    if re.match(
        r"\s*(?:[-/+]|(?:out of|to|or)\s+\d|and\s+\d+(?:\.\d+)?%?\s*(?:attendance|$)|(?:classes|lectures|days|hours|sessions|marks|points)\b)",
        right,
    ):
        return None
    n = Decimal(m["value"])
    if not 0 <= n <= 100:
        return None
    mod = m["modifier"] or "exactly"
    if mod in ("almost", "nearly", "less than") or mod.endswith(("below", "under")):
        return n, "below"
    if mod == "more than" or mod.endswith(("over", "above")):
        return n, "above"
    if mod == "exactly":
        return n, "exact"
    return n, mod


def scenario(question):
    q = question.casefold()
    if not re.search(r"\battendance\b", q):
        return None
    exam = bool(re.search(r"\b(?:exams?|examinations?|midterms?|finals?)\b", q))
    course = bool(
        re.search(
            r"\b(?:course grades?|final grades?|pass (?:the |my )?(?:class|course)|affect my grades?)\b",
            q,
        )
    )
    placement = bool(re.search(r"\bplacements?\b", q))
    grades = bool(GRADES.search(q))
    if placement:
        scope = "multiple" if exam or course else "placements"
    elif exam or course:
        scope = "exam eligibility" if exam else "course grades"
    elif re.search(
        r"\b(?:scholarship|leave|sports|tuition|record|track|correct|portal|penalty|fine|fees?|calculate|lectures?|classes|skip|how many|days)\b",
        q,
    ):
        return None
    elif grades or re.search(r"\d|\b(?:minimum|low|shortage|eligib\w*)\b", q):
        scope = "unknown"
    else:
        return None
    return Attendance(scope, grades, reading(q))
