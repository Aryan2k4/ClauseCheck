"""Behaviour tests. Production code has no access to the expected answers."""

import pytest

from clausecheck.models import load_models
from clausecheck.storage import Repository


@pytest.mark.parametrize(
    "initial,second,expected",
    [
        (0.81, ("gate A", 1.8), 1.8),
        (0.81, ("gate B", 1.8), 0.81),
        (0.81, ("gate A", 0.95), 0.81),
        (-0.2, ("gate A", 2.0), -0.2),
        (1.4, ("gate A", 1.7), 1.4),
    ],
)
def test_borderline_span_confirmation(initial, second, expected):
    from clausecheck.evidence import checked_reads

    class Reader:
        def read_spans(self, question, texts):
            assert texts == ["Use gate A for entry and gate B for exit."]
            if question == "Where do I enter?":
                return [("gate A", initial)]
            assert question == "where do i enter"
            return [second]

    assert checked_reads(
        Reader(), "Where do I enter?", ["Use gate A for entry and gate B for exit."]
    ) == [("gate A", expected)]


@pytest.fixture(scope="module")
def index():
    db = Repository("sqlite://")
    try:
        yield db.index(load_models())
    finally:
        db.close()


@pytest.mark.parametrize(
    "question,section,required",
    [
        (
            "Where can we book a space for a study group?",
            "Study rooms",
            "library portal",
        ),
        (
            "Where can I reserve a spot with my friends to study?",
            "Study rooms",
            "library portal",
        ),
        (
            "I can’t remember my password. How do I get a new one?",
            "Password reset",
            "account recovery",
        ),
        ("Where can I get a new password?", "Password reset", "student portal"),
        (
            "I misplaced my ID. Where can I get another one?",
            "Replacement ID",
            "student services desk",
        ),
    ],
)
def test_paraphrases(index, question, section, required):
    response = index.ask(question)
    assert response["status"] == "answered"
    (citation,) = response["citations"]
    assert citation["section"] == section
    assert required in response["answer"]
    assert citation["id"] == response["candidates"][0]["id"]


def test_both_recoveries_in_one_message(index):
    question = (
        "I forgot my password. Where can I get a new one? Where can my classmates book a place to study?"
    )
    result = index.ask(question)
    assert result["status"] == "answered"
    assert [x["citations"][0]["section"] for x in result["parts"]] == [
        "Password reset",
        "Study rooms",
    ]
    assert "student portal" in result["parts"][0]["answer"]
    assert "library portal" in result["parts"][1]["answer"]


@pytest.mark.parametrize(
    "question",
    [
        "What is the capacity of the study rooms?",
        "What kind of projector does the study room have?",
        "How many people are allowed in a room?",
        "Can I renew my laptop?",
        "Can I renew my library card?",
        "How do I apply for a scholarship?",
        "How much does it cost to reserve a study room?",
        "When does the library close on Monday?",
    ],
)
def test_related_topic_is_not_an_answer(index, question):
    response = index.ask(question)
    assert response["status"] == "unsupported"
    assert response["citations"] == []


def test_no_retrieval_cache_mutation_or_fabricated_span(index, monkeypatch):
    q = "Where can my classmates reserve a place to study together?"
    old_rank = index.rank(q)["hybrid"]
    r = index.ask(q, "quote")
    assert r["citations"][0]["scores"]["reader"] > 0
    assert r["answer"] == r["citations"][0]["text"]
    assert r["retrieval_note"]
    assert not any("reader" in h for h in old_rank)
    for span, score in [("an invented address", 9.8), ("the library portal", -1.0)]:
        monkeypatch.setattr(
            index.models,
            "read_spans",
            lambda q, texts, value=(span, score): [value] * len(texts),
        )
        assert index.ask(q)["status"] == "unsupported"

    def failure(*args):
        raise RuntimeError("simulated reader failure")

    monkeypatch.setattr(index.models, "read_spans", failure)
    assert index.ask(q)["status"] == "unsupported"


@pytest.mark.parametrize(
    "question,sections",
    [
        ("How do I renew it?", {"Renewals", "Scholarship renewal"}),
        ("What time does the library open?", {"Opening hours", "Weekend hours"}),
        ("When do I return it?", {"Borrowing", "Laptop loans"}),
    ],
)
def test_ask_for_context_then_follow_every_choice(index, question, sections):
    result = index.ask(question)
    assert result["status"] == "ambiguous"
    assert not result["citations"]
    selected = set()
    for label, clarification in result["follow_ups"].items():
        answer = index.ask(clarification)
        assert answer["status"] == "answered"
        (citation,) = answer["citations"]
        assert label == f"{citation['source']} · {citation['section']}"
        selected.add(citation["section"])
    assert selected == sections


def test_ambiguous_pronoun_vs_plural(index):
    items = "I borrowed a laptop and a camera. "
    singular = index.ask(items + "When must I return it?")
    final = singular["parts"][-1]
    assert final["status"] == "ambiguous"
    assert not final["citations"]
    assert set(final["follow_ups"]) == {"laptop", "camera"}
    plural = index.ask(items + "When are they due?")
    assert plural["status"] == "answered"
    assert len(plural["parts"]) == 2
    assert "7 days" in plural["parts"][0]["answer"]
    assert "3 days" in plural["parts"][1]["answer"]


def test_missing_quantity_or_fee_does_not_block_other_intents(index):
    result = index.ask("Where can I reserve a study room and how many people can it fit?")
    assert result["status"] == "partial"
    assert "library portal" in result["parts"][0]["answer"]
    assert not result["parts"][1]["citations"]
    result = index.ask("What is the fee for borrowing a camera and how long can I keep it?")
    assert result["status"] == "partial"
    assert not result["parts"][0]["citations"]
    assert "3 days" in result["parts"][1]["answer"]


def test_shared_question_with_changed_subject_or_date(index):
    first, second = index.ask("When is my book due and what about a camera?")["parts"]
    assert "21 days" in first["answer"] and "3 days" in second["answer"]
    result = index.ask("Can I bring my friend into the hostel at 6 PM on Monday and what about Sunday?")
    assert result["status"] == "partial"
    assert "inside" in result["parts"][0]["reason"]
    assert "hostel" in result["parts"][1]["question"]
    assert not result["parts"][1]["citations"]


def test_earlier_checkout_can_reverse_the_order(index):
    result = index.ask("I borrowed a book 20 days ago and a camera 1 day ago. Which is due first?")
    note = result["comparison"]
    assert note.index("21 days") < note.index("3 days")
    assert "1 day left" in note and "2 days left" in note


def test_shared_requirements_come_from_the_text():
    from clausecheck.answers import common_requirements

    def answer(i, text):
        return {"status": "answered", "citations": [{"id": i, "text": text}]}

    parts = [
        answer(1, "Bring a valid climbing permit and a map for the walk."),
        answer(2, "Show your climbing permit at reception."),
    ]
    assert "climbing permit" in common_requirements(parts)
    parts[1] = answer(2, "Show your climbing permit or a pass.")
    assert common_requirements(parts) == ""


def test_new_subjects_same_guide_then_select_one_with_an_independent_question():
    db = Repository("sqlite://")
    models = load_models()
    try:
        rules = [
            {
                "source": "Recreation Centre",
                "section": f"{sport.capitalize()} access",
                "version": 1,
                "text": f"To renew a {sport} permit visit the {desk} office before the permit expires.",
            }
            for sport, desk in [("climbing", "climbing"), ("sailing", "marina")]
        ]
        rules.append(
            {
                "source": "Arts Office",
                "section": "Lockers",
                "version": 1,
                "text": "To replace a lost locker key go to the music desk with your access card.",
            }
        )
        db.publish(rules, models)
        idx = db.index(models)
        query = "How do I renew my permit and when must I return a borrowed laptop?"
        r = idx.ask(query)
        assert r["status"] == "partial"
        first, second = r["parts"]
        assert first["status"] == "ambiguous" and not first["citations"]
        assert len(first["follow_ups"]) == 2
        assert "7 days" in second["answer"]
        for label, choice in first["follow_ups"].items():
            clarified = idx.ask(choice + "\n" + second["question"])
            assert clarified["status"] == "answered"
            assert clarified["parts"][0]["citations"][0]["section"] in label
            assert "7 days" in clarified["parts"][1]["answer"]
        lost = "I misplaced my locker key. Where can I get another one?"
        assert "music desk" in idx.ask(lost)["answer"]
        db.publish(
            [
                dict(
                    rules[-1],
                    version=2,
                    text=rules[-1]["text"].replace("music desk", "arts desk"),
                )
            ],
            models,
        )
        newer = db.index(models).ask(lost)
        assert "arts desk" in newer["answer"] and "music desk" not in newer["answer"]
        assert newer["citations"][0]["version"] == 2
    finally:
        db.close()
