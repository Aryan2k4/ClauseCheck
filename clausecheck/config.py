"""Read configuration once. No signing secret or account credentials in source."""

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from fetch_models import ROOT


@dataclass(frozen=True)
class Settings:
    db_url: str
    origin: str
    redis_url: str
    session_seconds: int
    query_limit: int
    login_limit: int
    demo: bool
    data: Path
    admin_email: str
    admin_password: str
    legacy_key: str

    @classmethod
    def read(cls, db_url: object = None) -> "Settings":
        directory = Path(os.getenv("CC_DATA", ROOT / "runtime"))
        directory.mkdir(exist_ok=True, parents=True)
        base = os.getenv("CC_ORIGIN", "https://localhost:8771").rstrip("/")
        url = urlparse(base)
        if (
            url.scheme != "https"
            or not url.hostname
            or url.username
            or url.query
            or url.path
            or url.fragment
        ):
            raise RuntimeError("Set CC_ORIGIN to one HTTPS origin.")
        if db_url is not None and hasattr(db_url, "render_as_string"):
            db_url = db_url.render_as_string(hide_password=False)
        return cls(
            str(
                db_url
                or os.getenv("CC_DATABASE_URL")
                or "sqlite:///" + (directory / "campus.db").as_posix()
            ),
            base,
            os.getenv("CC_REDIS_URL", ""),
            max(60, int(os.getenv("CC_SESSION_SECONDS", "28800"))),
            max(1, int(os.getenv("CC_QUERIES_PER_MINUTE", "30"))),
            max(1, int(os.getenv("CC_LOGIN_LIMIT", "8"))),
            os.getenv("CC_SEED_DEMO", "0") == "1",
            directory,
            os.getenv("CC_ADMIN_EMAIL", "").strip().lower(),
            os.getenv("CC_ADMIN_PASSWORD", ""),
            os.getenv("CC_ADMIN_TOKEN", ""),
        )
