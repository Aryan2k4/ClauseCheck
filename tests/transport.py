"""Real HTTPS/CSRF fixture for the original API assertions. Never imported by the app."""

import os
from contextlib import contextmanager
from secrets import token_urlsafe
from unittest.mock import patch

from fastapi.testclient import TestClient

from clausecheck.api import create_app

ORIGIN = "https://localhost:8771"
ADDRESS = "owner@example.test"
TEST_SECRET = token_urlsafe(32)


def environment():
    return dict(
        CC_ORIGIN=ORIGIN,
        CC_ADMIN_EMAIL=ADDRESS,
        CC_ADMIN_PASSWORD=TEST_SECRET,
        CC_SEED_DEMO="1",
        CC_REDIS_URL="",
        CC_LOGIN_LIMIT="20",
        CC_QUERIES_PER_MINUTE="60",
    )


def login(client, address, password):
    client.headers["Origin"] = ORIGIN
    client.headers["X-CSRF-Token"] = client.get("/api/session").json()["csrf"]
    result = client.post("/api/login", json={"email": address, "password": password})
    assert result.status_code == 200, result.text
    client.headers["X-CSRF-Token"] = result.json()["csrf"]
    return result.json()["user"]


@contextmanager
def signed_in(url):
    with patch.dict(os.environ, environment()):
        app = create_app(url)
        with TestClient(app, base_url=ORIGIN) as browser:
            login(browser, ADDRESS, os.environ["CC_ADMIN_PASSWORD"])
            yield browser
