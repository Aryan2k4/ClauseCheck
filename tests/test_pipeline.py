from dataclasses import asdict
from io import BytesIO
from secrets import token_urlsafe
from time import sleep

import pytest
from pypdf import PdfWriter

from clausecheck.documents import chunk, parse_file
from clausecheck.models import load_models
from clausecheck.search import verify_citation, verify_span
from clausecheck.storage import Conflict, Repository
from policies import RULES
from tests.transport import signed_in


@pytest.fixture(scope="module")
def models():
    return load_models()


@pytest.fixture
def repo(tmp_path):
    db = Repository("sqlite:///" + (tmp_path / "test.db").as_posix())
    yield db
    db.close()


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("CC_ADMIN_TOKEN", TOKEN)
    with signed_in("sqlite:///" + (tmp_path / "api.db").as_posix()) as browser:
        yield browser


TOKEN = token_urlsafe(32)
AUTH = {"Authorization": "Bearer " + TOKEN}


def test_searchable_pdf_and_page_citation(client):
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    pdf = PdfWriter()
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    fonts = DictionaryObject({NameObject("/F1"): font})
    for content in (
        "Art exhibitions are held on campus.",
        "The pottery studio opens at noon every Friday.",
    ):
        page = pdf.add_blank_page(width=500, height=600)
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): fonts})
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 12 Tf 20 300 Td ({content}) Tj ET".encode())
        page[NameObject("/Contents")] = pdf._add_object(stream)
    out = BytesIO()
    pdf.write(out)
    response = client.post(
        "/api/import",
        headers=AUTH,
        files={"file": ("art.pdf", out.getvalue(), "application/pdf")},
        data={"source": "Art School", "section": "Studios", "version": 1},
    )
    assert response.status_code == 200, response.text
    answer = client.post(
        "/api/ask", json={"question": "When does the pottery studio open on Friday?"}
    ).json()
    assert answer["citations"][0]["page"] == 2
    assert "noon" in answer["answer"]


def test_chunk_overlap_and_page_boundaries():
    body = " ".join("word" + str(i) for i in range(220)) + "\fSecond page"
    parts = list(chunk(dict(RULES[0], text=body)))
    assert [(p.page, p.part) for p in parts] == [(1, 1), (1, 2), (1, 3), (2, 1)]
    assert parts[0].text.split()[-20:] == parts[1].text.split()[:20]
    assert parts[-1].text == "Second page"
    assert len(set(p.id for p in parts)) == 4
    assert parts == list(chunk(dict(RULES[0], text=body)))


def test_scan_or_wrong_extension():
    out = BytesIO()
    pdf = PdfWriter()
    pdf.add_blank_page(width=200, height=200)
    pdf.write(out)
    for file, data in [
        ("scan.pdf", out.getvalue()),
        ("file.exe", b"wrong"),
        ("zero.md", b""),
    ]:
        with pytest.raises(ValueError):
            parse_file(file, data, "Campus", "Topic", 1)


def test_immutable_publication_and_rollback(repo, models):
    before = repo.index(models)
    old = repo.counts()
    newer = dict(RULES[0], version=5, text="Return library books within 32 days.")
    conflict = dict(RULES[0], text="Incorrect")
    with pytest.raises(Conflict):
        repo.publish([newer, conflict], models)
    assert repo.counts() == old
    assert repo.index(models).snapshot == before.snapshot
    assert repo.publish([newer, newer], models)["added"] == 1
    assert repo.publish([newer], models)["added"] == 0
    current = repo.index(models)
    assert before.snapshot != current.snapshot
    assert not any("21 days" in p.text for p in current.passages)
    assert repo.history("Library Guide", "Borrowing")[0]["version"] == 5
    assert "32 days" in current.ask("When do I return a library book?", "quote")["answer"]


def test_vectors_survive_reopening_database(repo, models, monkeypatch):
    first = repo.index(models)
    monkeypatch.setattr(models, "embed", lambda texts: pytest.fail("unexpected re-embedding"))
    other = Repository(str(repo.db.url))
    assert first.snapshot == other.index(models).snapshot
    other.close()


def test_generated_answer_must_have_valid_support():
    assert verify_span("21 days", RULES[0]["text"], "How long?") == "21 days"
    assert verify_span("1 days", RULES[0]["text"], "How long?") is None
    assert verify_span("41 days", RULES[0]["text"], "How long?") is None
    assert (
        verify_span(
            "valid student ID",
            "Bring your card and valid student ID.",
            "What documents?",
        )
        is None
    )
    assert verify_span("bring pets", "Do not bring pets.", "What?") is None
    item = next(chunk(RULES[0]))
    with pytest.raises(ValueError):
        verify_citation(dict(asdict(item), id="fake"), item)
    with pytest.raises(ValueError):
        verify_citation(dict(asdict(item), text="Changed"), item)


def test_generation_timeout_and_invention(monkeypatch, models, repo):
    index = repo.index(models)
    for replacement in [lambda *a: ("47 days", 2), lambda *a: (sleep(0.15), 1)]:
        monkeypatch.setattr(models, "generate", replacement)
        result = index.ask("How long can I keep a library book?", timeout=0.01)
        assert result["method"] == "quotation"
        assert result["answer"] == RULES[0]["text"]


def test_unknown_and_conflicting_sources(repo, models):
    question = "How long can I keep a library book?"
    assert repo.index(models).ask("What is the library late fee?")["status"] == "unsupported"
    repo.publish(
        [
            dict(
                RULES[0],
                source="Library Guide B",
                text="Return library books within 22 days.",
            )
        ],
        models,
    )
    index = repo.index(models)
    # Control scores to exercise the tie decision independently of CPU rounding.
    rank = index.rank(question)
    matches = [
        index.passages.index(p)
        for p in index.passages
        if p.section == "Borrowing" and "Library" in p.source
    ]
    rank["hybrid"] = [
        dict(
            position=i,
            id=index.passages[i].id,
            rerank=4.0,
            dense=0.78,
            tfidf=0.5,
            fusion=0.05,
        )
        for i in matches
    ]
    r = index.ask(question)
    assert r["status"] == "ambiguous" and r["citations"] == []


@pytest.mark.parametrize("score,expected", [("72", "falls below"), ("75", "meets"), ("81", "meets")])
def test_attendance(repo, models, score, expected):
    r = repo.index(models).ask(f"Can I register for campus placements with {score}% attendance?")
    assert r["method"] == "calculation" and expected in r["answer"]
    assert "75%" in r["citations"][0]["text"]


def test_api_contract_and_vote(client):
    assert client.get("/").status_code == 200
    assert client.get("/api/health").json()["database"] == "sqlite"
    for payload in [
        {"question": " "},
        {"question": "a" * 501},
        {"question": "valid", "mode": "made-up"},
    ]:
        assert client.post("/api/ask", json=payload).status_code == 422
    r = client.post("/api/ask", json={"question": "How long can I keep a library book?"}).json()
    assert r["status"] == "answered" and r["citations"][0]["version"] == 2
    assert r["citations"][0]["text"] == RULES[0]["text"]
    assert "21 days" in r["answer"]
    assert client.post("/api/feedback/" + r["request_id"], json={"value": "up"}).status_code == 200
    assert client.get("/api/stats").json()["helpful"] == 1
    assert (
        client.get("/api/history", params={"source": "Library Guide", "section": "Borrowing"}).json()[1][
            "version"
        ]
        == 1
    )


def test_api_publishing(client):
    payload = {"rules": [dict(RULES[0], version=3, text="Return library books within 45 days.")]}
    assert client.post("/api/publish", json=payload).status_code == 401
    assert client.post("/api/publish", json=payload, headers=AUTH).json()["added"] == 1
    payload["rules"][0]["text"] = "Disagreement"
    assert client.post("/api/publish", json=payload, headers=AUTH).status_code == 409
    payload["rules"][0]["version"] = True
    assert client.post("/api/publish", json=payload, headers=AUTH).status_code == 422
    form = {"source": "Arts Handbook", "section": "Exhibitions", "version": "1"}
    r = client.post(
        "/api/import",
        headers=AUTH,
        files={"file": ("art.txt", b"Exhibitions open at noon.")},
        data=form,
    )
    assert r.json()["added"] == 1
    assert client.get("/api/evaluation").json()["matches_current"] is False
    assert client.get("/api/passages").status_code == 200
