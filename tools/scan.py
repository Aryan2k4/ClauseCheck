"""Check tracked source. Never echo possible secret values."""

import json
import re
import subprocess
import sys
from pathlib import Path


def main() -> None:
    # Scan a source ZIP as well as a Git checkout. Ignore only generated private paths.
    tracked = Path(".git").exists()
    args = [
        sys.executable,
        "-m",
        "detect_secrets",
        "scan",
        "--exclude-files",
        r"(^|/)(runtime|\.venv|\.mypy_cache|\.ruff_cache|\.pytest_cache|\.git|__pycache__|node_modules)(/|$)|(^|/)\.env($|\.)",
    ]
    if not tracked:
        args.append("--all-files")
    report = json.loads(subprocess.check_output(args))
    hits = report["results"]
    if tracked:
        files = subprocess.check_output(["git", "ls-files", "-z"]).decode().split("\x00")
        for name in files:
            if (
                Path(name).name.startswith(".env")
                or name.endswith((".key", ".pem", ".db", ".crt"))
                or name.startswith("runtime/")
            ):
                raise SystemExit("Private file in Git index: " + name)
    # Public model revision IDs and SHA-256 checksums are pinned input data.
    # Only allow this exact metadata shape. A credential on another line still fails.
    failed = 0
    for name, items in hits.items():
        lines = Path(name).read_text(encoding="utf8").splitlines()
        for item in items:
            line = lines[item["line_number"] - 1].strip()
            model = Path(name).name == "models.lock.json" and re.fullmatch(
                r'"(?:sha256|revision)": "(?:[a-f0-9]{40}|[a-f0-9]{64})",?', line
            )
            snapshot = Path(name).parent.name == "reports" and re.fullmatch(
                r'"snapshot": "[a-f0-9]{12}",?', line
            )
            if item["type"] == "Hex High Entropy String" and (model or snapshot):
                continue
            print(name, item["line_number"], item["type"])
            failed += 1
    if failed:
        raise SystemExit(1)
    print("Secret scan passed.")


if __name__ == "__main__":
    main()
