"""End-to-end checks for query planning, evidence independence and attribution."""

import pytest

from clausecheck.answers import notice_check, time_check
from clausecheck.models import load_models
from clausecheck.planning import MAX_PARTS
from clausecheck.storage import Repository
from tests.transport import signed_in


@pytest.fixture(scope="module")
def index():
    db = Repository("sqlite://")
    try:
        yield db.index(load_models())
    finally:
        db.close()


@pytest.mark.parametrize(
    "q,expected",
    [
        (
            "How long can I keep a library book, a camera and a laptop?",
            ["Library Guide", "Equipment Guide", "Equipment Guide"],
        ),
        (
            "What documents do I need for an exam and a bus pass?",
            ["Examination Rules", "Student Services"],
        ),
        (
            "How do I reset my password and connect to campus Wi-Fi?",
            ["IT Services", "IT Services"],
        ),
        (
            "When does the library open on Saturday and when are hostel visitors allowed?",
            ["Library Guide", "Residential Handbook"],
        ),
        (
            "How do I renew my scholarship, replace an ID and get a bus pass?",
            ["Student Services"] * 3,
        ),
        (
            "How long can I borrow a library book and can I renew it?",
            ["Library Guide"] * 2,
        ),
        (
            "How do I cancel my placement interview? When is my internship report due? What is the password reset expiry time?",
            ["Placement Handbook", "Placement Handbook", "IT Services"],
        ),
        (
            "I lost my student ID and have an exam tomorrow, can I still enter and how do I get a replacement?",
            ["Examination Rules", "Student Services"],
        ),
        (
            "Can I collect a laptop without ID and when must I return it?",
            ["Equipment Guide"] * 2,
        ),
        (
            "Can I register for placements with 74.99% attendance and renew a book?",
            ["Placement Handbook", "Library Guide"],
        ),
        (
            "When are hostel quiet hours?\nHow do I replace a lost student ID?",
            ["Residential Handbook", "Student Services"],
        ),
        (
            "When must I return a borrowed camera? What is the fine for a late book? How do I get a bus pass?",
            ["Equipment Guide", None, "Student Services"],
        ),
        (
            "What are the library opening and closing hours on weekdays?",
            ["Library Guide", None],
        ),
        (
            "I have 72% attendance and good assignment grades, can I sit for exams and register for placements?",
            [None, "Placement Handbook"],
        ),
        ("How do I get a bus pass? How much does it cost?", ["Student Services", None]),
        ("What is the library fine? How much is hostel rent?", [None, None]),
    ],
)
def test_each_part_is_independent(index, q, expected):
    result = index.ask(q, "quote")
    assert result["method"] == "multi", result["answer"]
    assert result["status"] == (
        "answered" if all(expected) else "partial" if any(expected) else "unsupported"
    )
    parts = result["parts"]
    assert len(parts) == len(expected)
    for item, source in zip(parts, expected, strict=True):
        assert item["question"] and item["reason"]
        assert item["candidates"]
        if source is None:
            assert item["status"] == "unsupported" and not item["citations"]
            continue
        (citation,) = item["citations"]
        assert item["answer"] == citation["text"]
        assert citation["source"] == source
        assert citation["id"] == item["candidates"][0]["id"]
        assert citation["page"] == 1
        assert citation["text"] in result["answer"]
    assert {c["id"] for c in result["citations"]} == {c["id"] for p in parts for c in p["citations"]}
    assert not result["comparison"]


def test_combines_evidence_and_shows_missing_requirements(index):
    result = index.ask("What documents do I need for an exam and a bus pass?")
    exam, bus = result["parts"]
    assert "student ID" in result["comparison"]
    assert "admit card" in exam["answer"] and "photograph" in bus["answer"]
    assert "photograph" not in exam["answer"]


def test_independent_numbers_and_computed_differences(index):
    result = index.ask("I borrowed a camera 4 days ago and a book 10 days ago. Which is overdue?")
    camera, book = result["parts"]
    assert "1 day past" in camera["reason"]
    assert "11 days before" in book["reason"]
    assert "3 days" in result["comparison"] and "21 days" in result["comparison"]
    assert "3 days" not in book["answer"]


def test_decimal_and_independent_deadline(index):
    result = index.ask(
        "Can I register for placements with 74.99% attendance, renew my book and return a laptop after 8 days?"
    )
    eligibility, renewal, loan = result["parts"]
    assert "74.99% falls below" in eligibility["answer"]
    assert "once" in renewal["answer"]
    assert "1 day past" in loan["reason"]


def test_documents_are_not_separate_questions(index):
    r = index.ask("Can I use my student ID and printed admit card to enter the exam hall?")
    assert "parts" not in r
    assert r["citations"][0]["section"] == "Exam admission"


def test_published_policies_and_snapshot_isolation():
    db = Repository("sqlite://")
    try:
        models = load_models()
        studio = {
            "source": "Art School",
            "section": "Studio access",
            "version": 1,
            "text": "The pottery studio opens at noon every Friday.",
        }
        rentals = {
            "source": "Outdoor Club",
            "section": "Kayak rentals",
            "version": 1,
            "text": "Return borrowed kayaks within 6 days.",
        }
        db.publish([studio, rentals], models)
        before = db.index(models)
        db.publish(
            [dict(rentals, version=2, text="Return borrowed kayaks within 8 days.")],
            models,
        )
        after = db.index(models)
        for idx, revision, period in [(before, 1, 6), (after, 2, 8)]:
            q = "When does the pottery studio open on Friday and how long can I keep a kayak?"
            result = idx.ask(q)
            studio_part, kayak_part = result["parts"]
            assert result["snapshot"] == idx.snapshot
            assert "noon" in studio_part["answer"]
            assert kayak_part["citations"][0]["version"] == revision
            assert f"{period} days" in kayak_part["answer"]
        assert before.snapshot != after.snapshot
        three = after.ask("What are the return deadlines for cameras, kayaks and library books?")
        assert all(x in three["comparison"] for x in ("3 days", "8 days", "21 days"))
    finally:
        db.close()


def test_api_contract_one_vote_and_safe_limit(tmp_path):
    with signed_in("sqlite:///" + (tmp_path / "mixed.db").as_posix()) as client:
        r = client.post(
            "/api/ask",
            json={"question": "How long can I keep a camera? How much is hostel rent?"},
        )
        assert r.status_code == 200
        data = r.json()
        assert data["status"] == "partial" and data["method"] == "multi"
        assert len(data["parts"]) == 2
        assert data["parts"][0]["citations"][0]["source"] == "Equipment Guide"
        assert not data["parts"][1]["citations"]
        assert (
            client.post("/api/feedback/" + data["request_id"], json={"value": "up"}).status_code == 200
        )
        stats = client.get("/api/stats").json()
        assert stats["queries"] == 1 and stats["helpful"] == 1
        assert stats["partial"] == 1 and stats["answered"] == 0
        limit = client.post(
            "/api/ask",
            json={"question": "When can I borrow a book? " * (MAX_PARTS + 1)},
        )
        assert limit.status_code == 422 and "parts" in limit.json()["detail"]


def test_intervals_and_notice_are_conditional():
    rule = "Visitors are allowed between 5 PM and 7 PM on weekdays."
    assert "outside" in time_check("Can they visit at 8 PM on Tuesday?", rule)
    assert not time_check("Can they visit at 6 PM on Saturday?", rule)
    assert not time_check("Can they visit at 7 PM?", rule)
    assert "inside" in time_check("Does 1 AM count?", "Quiet hours run from 10 PM to 6 AM.")
    notice = "Cancel your interview at least 48 hours in advance."
    assert "falls short" in notice_check("Can I cancel 24 hours before?", notice)
    assert "meets" in notice_check("Can I cancel 2 days in advance?", notice)
    assert not notice_check("Can I cancel 2 days after?", notice)


def test_ambiguous_scenario_retains_choices_and_other_evidence(index):
    r = index.ask(
        "My attendance is almost 75 and my grades are good. What happens? How long can I keep a library book?"
    )
    conditional, borrowing = r["parts"]
    assert conditional["status"] == "ambiguous" and conditional["follow_ups"]
    assert "21 days" in borrowing["answer"] and r["status"] == "partial"
