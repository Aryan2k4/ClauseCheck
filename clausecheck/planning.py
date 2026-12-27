"""Make independent evidence requests from a natural-language question.

The policy vocabulary and topic similarities come from the current index.
Grammar only proposes boundaries. Neither the planner nor a generated answer
can create a source, a deadline or a requirement.
"""

import re
from dataclasses import dataclass

import numpy as np
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

MAX_PARTS = 8
BREAK = re.compile(
    r"\s*(\?+|[!;]+|\.(?=\s)|\n+|"
    r",?\s*\b(?:and\s+(?:also|then)|as well as|plus|also|and|but|while|or|then|vs\.?|versus)\b|"
    r"(?<!\d),(?!\d)|,(?=\s)|[&+]|\s/\s)\s*",
    re.IGNORECASE,
)
ASK = re.compile(
    r"^(?:(?:please|also|and|then|so|now)\s+)*(?:what|when|where|which|who|why|how|"
    r"can|could|may|will|would|should|do|does|did|is|are|am|must|tell|explain|list|give|compare|"
    r"what's|i need to know|i want to know)\b",
    re.IGNORECASE,
)
ACTION = re.compile(
    r"^(?:lose|forget|apply|register|enter|attend|sit|borrow|keep|bring|take|return|renew|collect|"
    r"get|use|book|replace|submit|reserve|check|reset|cancel|pay|find|visit|request|"
    r"report|access|connect|join|pick up|open|close|arrive|leave)\b",
    re.IGNORECASE,
)
PERSON = re.compile(r"^(?:if |since |with |my |i\b|we\b|our |i'm |i've |having )", re.IGNORECASE)
GENERIC = re.compile(
    r"^(?:and |so |then )?(?:what (?:will |would |can |might )?happen(?:s)?(?: to me| now)?|"
    r"what (?:do|should|can) (?:i|we) do(?: now| next)?|what now|what about (?:this|that|it)|"
    r"what (?:are|is) (?:the )?(?:rules?|polic(?:y|ies)|consequences|next steps)(?: for (?:each|both|these|them))?|"
    r"am i eligible|is (?:that|this|it) (?:enough|ok|allowed)|which (?:one |is )?(?:is )?(?:due |comes )?(?:first|sooner|earlier|overdue|late|longer)|can i keep both|which (?:one )?can i keep longer|what are the deadlines|when (?:do i (?:need to |have to )?|must i |should i )?return (?:them|both))$",
    re.IGNORECASE,
)
# These words describe a request, not the subject of a policy.
STOP = ENGLISH_STOP_WORDS | {
    "need",
    "needed",
    "want",
    "happening",
    "does",
    "did",
    "happens",
    "happen",
    "good",
    "got",
    "like",
    "know",
    "campus",
    "student",
    "students",
    "tomorrow",
    "yesterday",
    "today",
    "almost",
    "currently",
    "just",
    "having",
    "tell",
    "minimum",
    "policy",
    "policies",
    "rule",
    "rules",
    "check",
    "able",
    "possible",
    "allowed",
    "apply",
    "use",
    "required",
    "time",
    "long",
    "soon",
    "university",
    "college",
    "help",
    "please",
    "grades",
    "grade",
    "marks",
    "assignment",
    "assignments",
    "gpa",
    "cgpa",
    "score",
    "scores",
}
TOKEN = re.compile(r"[^\W\d_]+(?:-[^\W\d_]+)*", re.UNICODE)
REFERENCE = re.compile(r"\b(it|them|this|that|these|those)\b", re.IGNORECASE)
SUBSTITUTE = re.compile(r"\b(?:another|a new|a replacement|a different)\s+one\b", re.IGNORECASE)
MISSING = re.compile(
    r"^(?:i(?:'ve| have)? |we(?:'ve| have)? )?(?:lost|misplaced|forgot|forgotten|can't remember|cannot remember|can’t remember) "
    r"(?:(?:my|our|the|a|an) )?([\w-]+(?: [\w-]+){0,3})$",
    re.IGNORECASE,
)
# A shared predicate may govern several objects: 'How long can I borrow A, B and C?'
LEAD = re.compile(
    r"^((?:.*\b)?(?:borrow|keep|return|renew|reserve|obtain|bring|access|use|collect|enter|"
    r"get|visit|take|need|apply for|register for|compare|between|about|for|of|on|to|with|from|in|"
    r"does|are|is|have|has|borrowed|lost)\s+)(.+)$",
    re.IGNORECASE,
)
TAIL = re.compile(
    r"^(.+?)\s+((?:return |opening |closing |visitor |loan |quiet )?(?:processing times?|durations?|limits?|times?|hours|timings|periods?|deadlines?|rules|policies|requirements|fees|charges|due dates?|documents|eligibility))$",
    re.IGNORECASE,
)
LINK = re.compile(
    r"\b(?:without|even if|as long as|provided that|because|unless|in case of|if i|if my)\b",
    re.IGNORECASE,
)


def root(word):
    word = word.casefold()
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith(("sses", "ches", "xes")):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def terms(text):
    return {root(w) for w in TOKEN.findall(text.casefold()) if w not in STOP}


@dataclass
class Clause:
    text: str
    before: str = ""
    topic: int = -1
    similarity: float = 0.0


def fragments(text):
    pieces = []
    last = 0
    sep = ""
    for match in BREAK.finditer(text):
        body = text[last : match.start()].strip()
        if body:
            pieces.append(Clause(body, sep))
            sep = ""
        sep += match.group(0)
        last = match.end()
    tail = text[last:].strip(" .!?")
    if tail:
        pieces.append(Clause(tail, sep))
    return pieces


class Planner:
    def __init__(self, index):
        self.index = index
        self.keys = [terms(t) for t in index.texts]
        self.headings = set().union(*(terms(p.section) for p in index.passages))
        self.vocab = set().union(*self.keys)
        self.labels = {f"For {p.source} · {p.section}, ": (p.source, p.section) for p in index.passages}

    def scope(self, q):
        """A choice supplies a subject hint. It never bypasses evidence checks."""
        if " · " in q and q.startswith("For "):
            for label, section in self.labels.items():
                if q.startswith(label) and q[len(label) :].strip():
                    return section, q[len(label) :]
        return None, q

    def replacement_question(self, q):
        """Recover the object of 'another one' from its own context, if unique."""
        parts = fragments(q)
        if len(parts) > 2 or not parts:
            return ""
        direct = re.fullmatch(
            r"(where|how) (?:can|could|may|do|should) (?:i|we) (?:get|request|obtain) (?:a |an |my )?(?:new|replacement) ([\w-]+(?: [\w-]+){0,2})",
            parts[0].text,
            re.IGNORECASE,
        )
        if len(parts) == 1 and direct and terms(direct[2]) & self.vocab:
            return f"{direct[1].capitalize()} can I get my {direct[2]} replaced?"
        loss = MISSING.fullmatch(parts[0].text)
        if not loss or not terms(loss[1]) & self.vocab:
            return ""
        kind = "How"
        if len(parts) == 2:
            request = re.fullmatch(
                r"(where|how) (?:can|could|may|do|should) (?:i|we) (?:get|request|obtain|apply for|order) "
                r"(?:another one|a new one|a replacement(?: one)?)",
                parts[1].text,
                re.IGNORECASE,
            )
            if not request:
                return ""
            kind = request[1].capitalize()
        return f"{kind} can I get my {loss[1]} replaced?"

    def link(self, pieces):
        # One encoder pass for the independent clause proposals. This avoids
        # running the expensive pair scorer at every punctuation mark.
        vec = self.index.models.embed([p.text for p in pieces])
        scores = vec @ self.index.matrix.T
        for p, row in zip(pieces, scores, strict=True):
            p.topic = int(np.argmax(row))
            p.similarity = float(row[p.topic])

    def anchor(self, text):
        """Recover a compact subject for a pronoun, without copying unrelated numbers."""
        # "collect a laptop without my ID ... return it" refers to the object
        # of the action, not to the last word in its condition.
        words = TOKEN.findall(re.split(r"\b(?:without|even if|unless)\b", text, flags=re.IGNORECASE)[0])
        for i in range(len(words) - 1, -1, -1):
            w = root(words[i])
            if w not in self.vocab or w in {
                "day",
                "hour",
                "week",
                "minute",
                "late",
                "fee",
                "cost",
                "return",
                "renew",
                "borrow",
                "pay",
                "open",
                "close",
            }:
                continue
            if (
                i
                and (root(words[i - 1]) in self.vocab or words[i - 1].lower() == "student")
                and not ACTION.fullmatch(words[i - 1])
            ):
                return " ".join(words[i - 1 : i + 1])
            return words[i]
        return ""

    def shared(self, a, b):
        """A detail and a question may belong together even with no shared words."""
        if min(a.similarity, b.similarity) > 0.33 and a.topic == b.topic:
            return True
        left = terms(a.text) & self.vocab
        right = terms(b.text) & self.vocab
        return bool(left and right and (left | right) <= self.keys[a.topic])

    def split(self, text):
        # Follow-up chips may include headings with conjunctions. Treat each
        # already planned line independently, preserving its selected section.
        if " · " in text and any(self.scope(line)[0] for line in text.splitlines()):
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            if len(lines) > MAX_PARTS:
                raise ValueError("Please send up to eight parts at a time.")
            return lines
        text = re.sub(r"(?m)(^|(?<=[?;!]))\s*\d{1,2}[.)]\s+", r"\1", text)
        parts = fragments(text)
        original = " ".join(text.split())
        if len(parts) < 2:
            return [original]
        if len(parts) > MAX_PARTS * 4:
            raise ValueError("Please send up to eight short questions at a time.")
        self.link(parts)
        groups = [parts[0]]
        for b in parts[1:]:
            a = groups[-1]
            x, y = a.text, b.text
            explicit = bool(ASK.match(y))
            hard = any(c in b.before for c in "?;\n!")
            same = self.shared(a, b)
            first = terms(x) & self.vocab
            second = terms(y) & self.vocab
            # Keep non-policy background (e.g. marks) attached to the actual request.
            if re.search(r"\b(?:opening|open)\s*$", x, re.IGNORECASE) and re.match(
                r"^(?:closing|close)\b", y, re.IGNORECASE
            ):
                head = re.split(r"\b(?:opening|open)\s*$", x, flags=re.IGNORECASE)[0]
                tail = re.sub(r"^(?:closing|close)\b", "", y, flags=re.IGNORECASE)
                a.text = x + tail
                b.text = head + y
                groups.append(b)
                continue
            if re.match(
                r"^(?:i |we )?have (?:an?|my) [\w -]+(?:tomorrow|today|next week)$",
                x,
                re.IGNORECASE,
            ) and re.match(
                r"^(?:can|may|could) i (?:still )?(?:enter|join|attend)$",
                y,
                re.IGNORECASE,
            ):
                noun = self.anchor(x)
                if noun:
                    a.text = y + " the " + noun
                    continue
            if re.fullmatch(r"(?i)(?:and |but )?(?:not|only|just)\s+\d+(?:\.\d+)?%?", y):
                split = False
            elif GENERIC.fullmatch(y) or re.fullmatch(
                r"which (?:one )?(?:do i need to|should i|must i) return first",
                y,
                re.IGNORECASE,
            ):
                if len(groups) > 1:
                    continue
                split = False
            elif SUBSTITUTE.search(y) and MISSING.fullmatch(x):
                split = False
            elif (
                len(groups) > 1
                and explicit
                and not ASK.match(x)
                and re.search(r"\b(?:it|them)\b", y, re.IGNORECASE)
            ) or hard:
                split = True
            elif (
                x.lower().startswith("for ")
                and "," in x
                and "but" in b.before
                and not explicit
                or not first
                and not ASK.match(x)
                and re.search(r"\b(?:assignment|mark|grade|score)s?\b", x, re.IGNORECASE)
                and re.search(r"\battendance\b", y, re.IGNORECASE)
                or not ASK.match(x)
                and not first
                and PERSON.match(x)
                or not explicit
                and not second
                and PERSON.match(x)
                and not ACTION.match(y)
                or not terms(x)
                or re.search(r"\b(?:between|both)\s+\d+\s*$", x, re.IGNORECASE)
            ):
                split = False
            elif explicit:
                split = bool(ASK.match(x) or (first and not same and not REFERENCE.search(y)))
                if re.match(r"^for\s+", x, re.IGNORECASE) and "," not in x and not ASK.match(x):
                    split = False
                if PERSON.match(x) and (same or SUBSTITUTE.search(y)):
                    split = False
                if not first and a.similarity < 0.35 and not ASK.match(x):
                    split = False
                if re.search(
                    r"^(?:where|how|what|when|can|do|is)\s+(?:do i |can i |i |it |that )?(?:get |use |replace |renew |report )?(?:this|it|that|them)\b",
                    y,
                    re.IGNORECASE,
                ) and not ASK.match(x):
                    split = False
                if re.search(r"[,\.]\s+(?:how|what|when|can|where|do)\b", x, re.IGNORECASE):
                    split = True
                if len(groups) > 1 and REFERENCE.search(y) and not same and not ASK.match(x):
                    split = True
            elif ACTION.match(y):
                split = bool(first or ASK.match(x)) and bool(second or REFERENCE.search(y))
            elif PERSON.match(y):
                split = bool(first and second and not same)
            else:
                separate = bool(first and second and not same)
                objects = bool(
                    LEAD.match(x)
                    and len(y.split()) <= 7
                    and not re.match(
                        r"^(?:not|no|only|at least|below|above|under|over)\b",
                        y,
                        re.IGNORECASE,
                    )
                )
                together = (
                    any((first | second) <= keys for keys in self.keys) if first and second else False
                )
                split = not together and (
                    separate or (objects and bool(terms(y)) and (bool(second) or not PERSON.match(x)))
                )
                if re.search(r"\b(?:vs|versus)\b", b.before, re.IGNORECASE):
                    split = True
            if split:
                groups.append(b)
            else:
                a.text = (x + b.before + y).strip()
                if b.similarity > a.similarity:
                    a.topic, a.similarity = b.topic, b.similarity
        if len(groups) < 2:
            return [original]
        if len(groups) > MAX_PARTS:
            raise ValueError(
                f"I found {len(groups)} parts. Please send up to {MAX_PARTS} at a time so each one can be checked."
            )
        return self.attach_facts(self.expand(groups))

    def expand(self, groups):
        """Distribute shared predicates and qualifiers, keeping the question order."""
        requests: list[str] = []
        for group in groups:
            q = group.text.strip()
            if requests:
                previous = requests[-1]
                subject = self.anchor(previous)
                hard = any(c in group.before for c in "?;\n!")
                # A short comparison can change one slot in a complete request.
                # Retain its predicate and conditions, e.g. "what about Friday?".
                change = re.fullmatch(
                    r"(?:what|how) about (?:an? |the |my )?([\w-]+(?: [\w-]+){0,2})",
                    q,
                    re.IGNORECASE,
                )
                if change and subject and ASK.match(previous) and not REFERENCE.search(q):
                    replacement = change[1]
                    if re.fullmatch(r"\w+days?|weekends?", replacement, re.IGNORECASE):
                        days = re.compile(r"\b(?:\w+days?|weekends?)\b", re.IGNORECASE)
                        q = (
                            days.sub(replacement, previous)
                            if days.search(previous)
                            else previous + " on " + replacement
                        )
                    elif terms(replacement) & self.vocab:
                        q = re.sub(
                            r"\b" + re.escape(subject) + r"\b",
                            replacement,
                            previous,
                            flags=re.IGNORECASE,
                        )
                if re.fullmatch(r"when (?:are they|are (?:these|both|those)) due", q, re.IGNORECASE):
                    q = "When must I return them"
                if (
                    subject
                    and REFERENCE.search(q)
                    and not any(p.source.casefold() in q.casefold() for p in self.index.passages)
                ):
                    # Prefer the antecedent that occurs together with the new
                    # action in actual policy text (e.g. reset + password).
                    action = terms(q) & self.vocab
                    options = self.referents(requests, action)
                    if len(options) == 1:
                        subject = options[0]
                    if len(options) <= 1:
                        q = re.sub(r"\b(?:it|them)\b", "the " + subject, q, flags=re.IGNORECASE)
                    elif re.search(r"\bthem\b", q, re.IGNORECASE):
                        for option in options:
                            requests.append(re.sub(r"\bthem\b", "the " + option, q, flags=re.IGNORECASE))
                        continue
                    elif re.search(r"\bit\b", q, re.IGNORECASE):
                        # Leave a genuinely singular, ambiguous reference for the
                        # clarification stage instead of silently picking the last.
                        requests.append(q)
                        continue
                if MISSING.fullmatch(q.split(",")[0]) and not PERSON.match(q):
                    q = "I " + q
                if not hard and ACTION.match(q) and ASK.match(previous):
                    stem = re.match(
                        r"^((?:how (?:soon|early|long) |when |where |how )?(?:can|could|do|should|may|must|will|would) (?:i|we|students) )",
                        previous,
                        re.IGNORECASE,
                    )
                    if stem:
                        q = stem[1] + q
                elif not hard and not ASK.match(q) and not PERSON.match(q):
                    lead = LEAD.match(
                        re.split(r"\s+(?:for|after)\s+\d+\s+", previous, flags=re.IGNORECASE)[0]
                    )
                    if re.match(r"^(?:need|have|want)\b", q, re.IGNORECASE):
                        q = "I " + q
                    elif lead and not ACTION.match(q):
                        prefix = lead[1]
                        if q.lower().startswith("to ") and prefix.lower().endswith("for "):
                            prefix = prefix[:-4]
                        q = prefix + q
                    tail = TAIL.match(group.text)
                    if (
                        tail
                        and not TAIL.match(previous)
                        and len(previous.split()) < 8
                        and not ACTION.search(previous)
                    ):
                        requests[-1] = previous + " " + tail[2]
                if (
                    subject
                    and re.search(
                        r"\b(?:he|she|i|we)\s+(?:have|borrowed|borrow|keep|need)\b",
                        previous,
                        re.IGNORECASE,
                    )
                    and re.fullmatch(
                        r"(?:an? |the )?[\w -]+ (?:for \d+ (?:days?|hours?|minutes?)|\d+ (?:days?|hours?|minutes?) ago)",
                        group.text,
                        re.IGNORECASE,
                    )
                    and not re.search(r"\d", previous)
                ):
                    duration = re.search(
                        r" (?:for \d+ (?:days?|hours?|minutes?)|\d+ (?:days?|hours?|minutes?) ago)$",
                        group.text,
                        re.IGNORECASE,
                    )
                    if duration:
                        requests[-1] += duration[0]
                if (
                    subject
                    and ASK.match(q)
                    and not terms(q) & terms(previous)
                    and re.search(
                        r"\b(?:bring|arrive|its|expire|return|renew|penalty|fee|fine|refund|late|overdue)\b",
                        q,
                        re.IGNORECASE,
                    )
                    and not (
                        terms(q)
                        & self.vocab
                        - {
                            "bring",
                            "arrive",
                            "return",
                            "renew",
                            "late",
                            "expire",
                            "hour",
                            "fee",
                            "fine",
                            "time",
                        }
                    )
                ):
                    q += " for the " + subject
            requests.append(q)

        # Preserve user conditions on parallel actions without transferring them
        # between independent sentences.
        shared_end = re.search(
            r"\s+(?:without|with no|if i (?:lack|don't have))\s+.+$",
            requests[-1],
            re.IGNORECASE,
        )
        if shared_end and ACTION.match(groups[-1].text) and not re.search(r"[?;\n!]", groups[-1].before):
            for j in range(len(requests) - 2, -1, -1):
                if not ASK.match(requests[j]) or LINK.search(requests[j]):
                    break
                requests[j] += shared_end[0]
                if re.search(r"[?;\n!]", groups[j].before):
                    break
        if len(requests) > MAX_PARTS:
            raise ValueError("Please send up to eight parts at a time.")
        return requests

    def referents(self, requests, action):
        anchors = list(dict.fromkeys(filter(None, (self.anchor(r) for r in requests))))
        matches = [
            a
            for a in anchors
            if action
            and any(
                terms(a) <= keys
                and all(t in keys or (len(t) > 3 and any(k.startswith(t) for k in keys)) for t in action)
                for keys in self.keys
            )
        ]
        return matches or anchors

    def attach_facts(self, requests):
        """A condition can belong to more than one later question. Keep it
        attached only where a rule could use it, never across arbitrary topics."""
        attached = set()
        for i, statement in enumerate(requests):
            if ASK.match(statement):
                continue
            if re.search(
                r"\b(?:forgot|borrowed|checked out)\b", statement, re.IGNORECASE
            ) and not re.search(r"\d", statement):
                subject = terms(self.anchor(statement))
                if subject and any(
                    ASK.match(target)
                    and subject <= terms(target)
                    and re.search(r"\b(?:reset|return)\b", target, re.IGNORECASE)
                    for target in requests[i + 1 :]
                ):
                    attached.add(i)
            if re.search(r"\battendance\b", statement, re.IGNORECASE) and not re.search(
                r"\b(?:placements?|exams?|tests?)\b", statement, re.IGNORECASE
            ):
                for j in range(i + 1, len(requests)):
                    target = requests[j]
                    if re.search(r"\battendance\b", target, re.IGNORECASE):
                        break
                    if re.search(
                        r"\b(?:placements?|exams?|examinations?|course grades?)\b",
                        target,
                        re.IGNORECASE,
                    ) and re.search(
                        r"\b(?:register|registration|sit|write|apply|eligible|eligibility|qualify|allowed|attend|take|appear|participate)\b",
                        target,
                        re.IGNORECASE,
                    ):
                        requests[j] = statement + ", " + target
                        attached.add(i)
            # A lost document matters only where a candidate rule for the next
            # action actually mentions it. Keep the original replacement request.
            missing = re.search(
                r"\b(?:lost|misplaced|missing|forgot)\s+(?:(?:a|my|the)\s+)?([\w-]+(?: [\w-]+)?)$",
                statement,
                re.IGNORECASE,
            )
            if missing:
                obj = missing[1]
                for j in range(i + 1, len(requests)):
                    if re.search(r"\b(?:replace|replacement)\b", requests[j], re.IGNORECASE):
                        if re.search(
                            r"\b(?:get|request|order) (?:a )?replacement$",
                            requests[j],
                            re.IGNORECASE,
                        ):
                            requests[j] += " for my " + obj
                        if not terms(obj) & terms(requests[j]):
                            continue
                        attached.add(i)
                    elif (
                        ASK.match(requests[j])
                        and not terms(obj) & terms(requests[j])
                        and any(
                            obj.lower() in t.lower() and terms(requests[j]) & keys
                            for t, keys in zip(self.index.texts, self.keys, strict=True)
                        )
                    ):
                        requests[j] += " without my " + obj
        return [q for i, q in enumerate(requests) if i not in attached]


def paraphrase(question):
    """Normalize task wording, never invent policy values or a source name.
    A rewrite is a retrieval hint only. Validate using the original question."""
    q = question.strip(" .?!")
    for pattern, replacement in (
        (
            r"^(?:i |we )?(?:borrowed|checked out) (.+?) \d+(?:\.\d+)? (?:hours?|days?|minutes?) ago$",
            r"When must I return \1",
        ),
        (r"^what do i need for (.+)$", r"What must I bring for \1"),
        (r"^(?:i |we )?(?:borrowed|checked out) (.+?)$", r"When must I return \1"),
        (r"^when (?:is|will) (.+?) (?:be )?due$", r"When must I return \1"),
        (r"^i have (?:a |an )?(.+) overdue$", r"When must I return a \1"),
        (
            r"^(?:what|which) (?:papers|documents?|documentation|items?) (?:do i need|are (?:needed|required)) ",
            "What must I bring ",
        ),
        (
            r"^(?:what(?:'s| is| are) |compare )?(?:the )?(?:return (?:deadlines?|periods?|time limits?)|loan (?:durations?|periods?)) (?:for|of) (.+)$",
            r"When must I return \1",
        ),
        (r"\bcheck out\b", "borrow"),
        (r"\b(?:timings|opening times)\b", "opening hours"),
        (
            r"^(?:i |we )?(?:lost|lose|misplaced) (?:my |the |a )?(.+)$",
            r"How do I replace my \1",
        ),
        (
            r"^(?:i )?(?:have|need|want) to (?:sit|take|attend) (?:an? |my |the )?(.+)$",
            r"What should I bring for my \1",
        ),
        (
            r"^(?:i )?(?:have|borrowed|checked out|need) (.+?) (?:for|after) \d+(?:\.\d+)? (?:hours?|days?|minutes?)$",
            r"How long can I borrow \1",
        ),
        (
            r"^(?:i )?have (?:a |an )?(?:late|overdue|borrowed) (.+)$",
            r"When must I return a \1",
        ),
        (
            r"^(?:how long|when) (?:for|is) (?:a |my |the )?(.+)$",
            r"How long may I borrow a \1",
        ),
        (
            r"^(?:how long|when|what time) (?:can|should|do|must) (?:i|we) (?:keep|return) (.+)$",
            r"How long may I borrow \1",
        ),
    ):
        alt = re.sub(pattern, replacement, q, flags=re.IGNORECASE)
        if alt != q:
            return alt + "?"
    return ""
