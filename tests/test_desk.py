"""Test the revision and topic guarantees without teaching the engine the answers."""

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from clausecheck.documents import chunk
from public_demo.app import app
from public_demo.desk import TopicExpired, Topics, compare_versions


@pytest.fixture(scope="module")
def desk():
    base = "https://demo.example.test"
    with TestClient(app, base_url=base, headers={"origin": base}) as client:
        yield client


def test_selecting_a_part_carries_only_its_subject(desk):
    result = desk.post(
        "/api/ask", json={"question": "How long can I keep a library book and a camera?"}
    ).json()
    book, camera = [p["followup"] for p in result["parts"]]
    assert book["subject"] == "library book" and camera["subject"] == "camera"
    assert book["token"] != camera["token"]
    for topic, expected in ((book, "21 days"), (camera, "3 days")):
        response = desk.post(
            "/api/ask", json={"question": "When must I return it?", "context": topic["token"]}
        ).json()
        assert expected in response["answer"]
        assert topic["subject"] in response["interpreted"]
        assert not any(c.isdigit() for c in response["interpreted"])
    book_reply = desk.post(
        "/api/ask", json={"question": "Can I renew it?", "context": book["token"]}
    ).json()
    assert book_reply["citations"][0]["section"] == "Renewals"
    camera_reply = desk.post(
        "/api/ask", json={"question": "Can I renew it?", "context": camera["token"]}
    ).json()
    assert camera_reply["status"] == "unsupported" and not camera_reply["citations"]
    assert "followup" not in camera_reply
    fresh = "How do I replace my student ID?"
    other = desk.post("/api/ask", json={"question": fresh, "context": book["token"]}).json()
    assert other["interpreted"] == fresh and other["citations"][0]["section"] == "Replacement ID"


def test_context_is_an_opaque_reference(desk):
    for bad, code in [("expired", 422), ({"text": "invented"}, 422), ("A" * 32, 409)]:
        assert (
            desk.post("/api/ask", json={"question": "Can I renew it?", "context": bad}).status_code
            == code
        )
    assert desk.post("/api/ask", json={"question": "How do I renew it?"}).json()["status"] == "ambiguous"


def test_snapshot_expiry_and_eviction(desk):
    index = app.state.index
    memory = Topics(index, capacity=1, ttl=10)
    part = index.ask("When do I return my library book?", timeout=0)
    memory.offer(index, part, "Return my library book", now=0)
    first = part["followup"]["token"]
    memory.offer(index, part, "Return my library book", now=1)
    second = part["followup"]["token"]
    with pytest.raises(TopicExpired):
        memory.expand(index, "Can I renew it?", first, now=2)
    entry = memory.items[second]
    memory.items[second] = replace(entry, snapshot="outdated")
    with pytest.raises(TopicExpired):
        memory.expand(index, "Can I renew it?", second, now=3)
    memory.items[second] = entry
    with pytest.raises(TopicExpired):
        memory.expand(index, "Can I renew it?", second, now=11)
    assert not memory.items


def test_historical_text_is_never_an_active_citation(desk):
    live = desk.get("/api/sources").json()
    (loan,) = [r for r in live if r["source"] == "Library Guide" and r["section"] == "Borrowing"]
    assert "21 days" in loan["text"] and "14 days" not in loan["text"]
    revisions = desk.get("/api/revisions/" + loan["id"]).json()
    assert revisions["version"] == 2
    (old,) = revisions["previous"]
    assert old["version"] == 1
    assert {"kind": "removed", "text": "14"} in old["changes"]
    assert {"kind": "added", "text": "21"} in old["changes"]
    assert desk.get("/api/revisions/missing").status_code == 404


def test_revision_diff_excludes_other_sections_and_reconstructs_each_text():
    row = {"source": "Labs", "section": "Opening", "version": 6, "text": "The studio opens at nine."}
    old = "The workshop opens at eight on weekdays."
    rows = [row, dict(row, version=1, text=old), dict(row, version=3, section="Closing")]
    (result,) = compare_versions(next(chunk(row)), rows)
    assert result["version"] == 1
    for omit, expected in [("removed", row["text"]), ("added", old)]:
        assert " ".join(x["text"] for x in result["changes"] if x["kind"] != omit) == expected
