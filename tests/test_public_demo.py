"""Public browsing must be isolated from private accounts, data and mutations."""

import pytest
from fastapi.testclient import TestClient

from public_demo.app import app

BASE = "https://demo.example.test"


@pytest.fixture(scope="module")
def client():
    with TestClient(app, base_url=BASE, headers={"origin": BASE}) as client:
        yield client


def test_mixed_source_verification(client):
    sources = {row["id"]: row for row in client.get("/api/sources").json()}
    assert client.get("/health").json()["passages"] == len(sources)
    result = client.post(
        "/api/ask", json={"question": "How long can I keep a library book and a camera?"}
    ).json()
    assert result["status"] == "answered" and len(result["parts"]) == 2
    assert "21 days" in result["answer"] and "3 days" in result["answer"]
    assert result["generated_tokens"] == 0
    assert len(result["citations"]) == 2
    for citation in result["citations"]:
        assert sources[citation["id"]].items() <= citation.items()


def test_missing_policy_is_not_an_answer(client):
    result = client.post(
        "/api/ask", json={"question": "How long can I keep a library book? What is the late fee?"}
    ).json()
    assert result["status"] == "partial"
    assert result["parts"][1]["status"] == "unsupported"
    assert not result["parts"][1]["citations"]


def test_no_private_endpoints(client):
    for route in ("users", "history", "documents", "session", "audit", "notifications"):
        assert client.get("/api/" + route).status_code == 404
    for route in ("login", "register", "documents", "publish"):
        assert client.post("/api/" + route, json={}).status_code == 404
    assert client.get("/assets/models.lock.json").status_code == 404


def test_guardrails(client):
    assert client.post("/api/ask", json={"question": "a" * 501}).status_code == 422
    assert client.post("/api/ask", json={"question": "a" * 4500}).status_code == 413
    assert (
        client.post(
            "/api/ask", json={"question": "hello"}, headers={"origin": "https://elsewhere.test"}
        ).status_code
        == 403
    )
    assert client.post("/api/ask", json={"question": "hello", "role": "admin"}).status_code == 422
    assert client.post("/api/ask", content="hello").status_code == 415
    assert "frame-ancestors 'none'" in client.get("/").headers["content-security-policy"]
