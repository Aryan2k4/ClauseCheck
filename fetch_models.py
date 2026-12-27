"""Install the pinned model snapshots. No user data goes to Hugging Face."""

import hashlib
import json
import os
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODEL_DIR = Path(os.getenv("CC_MODELS", ROOT / "runtime/models"))
LOCK = json.loads((ROOT / "models.lock.json").read_text())
MODEL_SET = "-".join(item["revision"][:8] for item in LOCK.values())


def valid(target, item):
    if not target.is_file() or target.stat().st_size != item["bytes"]:
        return False
    with target.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == item["sha256"]


def install(name):
    spec = LOCK[name]
    dest = MODEL_DIR / name
    dest.mkdir(parents=True, exist_ok=True)
    for item in spec["files"]:
        target = dest / Path(item["path"]).name
        if valid(target, item):
            continue
        owner = spec.get("owner", "Xenova")
        url = f"https://huggingface.co/{owner}/{name}/resolve/{spec['revision']}/{item['path']}"
        tmp = target.with_suffix(".part")
        for attempt in range(3):
            try:
                with (
                    urllib.request.urlopen(url, timeout=100) as src,
                    tmp.open("wb") as out,
                ):
                    total = 0
                    while block := src.read(1024 * 1024):
                        total += len(block)
                        if total > item["bytes"]:
                            raise ValueError("Unexpected model size")
                        out.write(block)
                if not valid(tmp, item):
                    raise ValueError("Model integrity check failed")
                tmp.replace(target)
                break
            except (OSError, ValueError):
                tmp.unlink(missing_ok=True)
                if attempt == 2:
                    raise
                time.sleep(attempt + 1)
    print(f"Verified {name} at {spec['revision'][:8]}", flush=True)


if __name__ == "__main__":
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(install, LOCK))
