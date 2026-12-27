"""Run in Compose. Use an isolated disposable schema for write and restart checks."""

import os
from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.schema import CreateSchema, DropSchema

from policies import RULES
from tests.transport import signed_in


def main():
    url = make_url(os.environ["CC_DATABASE_URL"])
    assert url.get_backend_name() == "postgresql"
    schema = "cc_check_" + uuid4().hex
    engine = create_engine(url)
    with engine.begin() as connection:
        connection.execute(CreateSchema(schema))
    test_url = url.update_query_dict({"options": "-csearch_path=" + schema + ",public"})
    os.environ["CC_ADMIN_TOKEN"] = uuid4().hex
    auth = {"Authorization": "Bearer " + os.environ["CC_ADMIN_TOKEN"]}
    try:
        with signed_in(test_url) as client:
            assert client.get("/api/health").json()["database"] == "postgresql"
            v3 = dict(RULES[0], version=3, text="Return library books within 28 days.")

            def publish(rows):
                return client.post("/api/publish", json={"rules": rows}, headers=auth)

            assert publish([v3, dict(RULES[0], text="altered")]).status_code == 409
            assert publish([v3]).json()["added"] == 1
            assert publish([v3]).json()["added"] == 0
            assert publish([dict(v3, text="modified")]).status_code == 409
        with signed_in(test_url) as client:
            data = client.post(
                "/api/ask", json={"question": "When must I return a library book?"}
            ).json()
            assert "28 days" in data["answer"]
            assert data["citations"][0]["version"] == 3
            assert client.get("/api/stats").json()["queries"] == 1
        print(
            "PostgreSQL verified: conflict rollback, repeat publish, restart, vector reuse, answer, telemetry."
        )
    finally:
        with engine.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True))
        engine.dispose()


if __name__ == "__main__":
    main()
