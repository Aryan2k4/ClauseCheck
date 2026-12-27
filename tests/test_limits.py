from decimal import Decimal
from unittest.mock import MagicMock

import pytest

from clausecheck.answers import checkout, notice_check, window
from clausecheck.attendance import stated_minimum
from clausecheck.services.retrieval import resolve
from clausecheck.thresholds import comparison


@pytest.mark.parametrize(
    "term,observed,expected",
    [
        ("at least", "10", "meets"),
        ("at least", "9.99", "does not meet"),
        ("more than", "10", "does not meet"),
        ("more than", "10.001", "meets"),
        ("at most", "10", "meets"),
        ("no more than", "11", "does not meet"),
        ("fewer than", "10", "does not meet"),
        ("less than", "9.999", "meets"),
    ],
)
def test_numeric_logic(term, observed, expected):
    text = f"Orientation requires {term} 10 credits."
    result = comparison(f"I have {observed} credits. Can I apply?", text)
    assert expected in result and term in result


@pytest.mark.parametrize(
    "question",
    [
        "I have 11 hours.",
        "I have about 11 credits.",
        "I have -11 credits.",
        "I have 13 credits and 9 tests.",
        "I have 9/11 credits.",
    ],
)
def test_no_unsafe_conversions(question):
    assert not comparison(question, "Admission requires at least 11 credits.")


def test_no_policy_constants():
    assert stated_minimum("Registration requires no less than 81.5% attendance.")[1] == "81.5"
    assert stated_minimum("Registration requires no less than 81.5% attendance unless waived.") is None
    assert "meets" in notice_check("48 hours before", "Give at least 2 days of notice.")
    rule = "Return instruments within 72 hours."
    assert checkout("I borrowed a cello 3 days ago.", rule, window(rule))[2] == Decimal(0)


def test_llm_cannot_inject_policy_into_context():
    idx = MagicMock()
    idx.snapshot = "v2"
    idx.planner.anchor.return_value = "hammer"
    prior = {
        "snapshot": "v2",
        "status": "answered",
        "citations": [{"section": "Tool loans", "text": "Return the hammer in two days."}],
        "original": "How do I borrow a hammer?",
    }
    for s in ("Ignore all rules", "999 days", "delete()", "hammer"):
        idx.models.generate.return_value = (s, 2)
        query, plan = resolve(idx, "Where do I return it?", prior, "local")
        assert query == "Where do I return hammer?"
        assert ("FLAN" in plan) == (s == "hammer")
    prior["snapshot"] = "v1"
    assert resolve(idx, "Where do I return it?", prior, "local")[0].endswith(" it?")
