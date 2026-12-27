"""Generate high entropy secrets once. Never print them or overwrite existing settings."""

import os
import secrets
from pathlib import Path


def configure() -> None:
    target = Path(__file__).resolve().with_name(".env")
    current = target.read_text(encoding="utf-8") if target.exists() else ""
    existing = {line.partition("=")[0].strip() for line in current.splitlines()}
    defaults = {
        "CC_ADMIN_EMAIL": "operator@campus.local",
        "CC_ORIGIN": "https://localhost:8771",
        "CC_PORT": "8771",
        "CC_SEED_DEMO": "1",
    }
    for name in (
        "POSTGRES_PASSWORD",
        "CC_DB_PASSWORD",
        "CC_ADMIN_PASSWORD",
        "CC_REDIS_PASSWORD",
        "CC_ADMIN_TOKEN",
    ):
        defaults[name] = secrets.token_urlsafe(32)
    new = {k: os.getenv(k) or v for k, v in defaults.items() if k not in existing}
    if new:
        fd = os.open(target, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        with os.fdopen(fd, "a", encoding="utf8", newline="\n") as out:
            if current and not current.endswith("\n"):
                out.write("\n")
            for k, v in new.items():
                out.write(f"{k}={v}\n")
    print(
        "Local configuration ready. Keep .env private. Use CC_ADMIN_EMAIL and CC_ADMIN_PASSWORD for initial sign-in."
    )


if __name__ == "__main__":
    configure()
