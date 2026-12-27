"""Only use with a fresh disposable CI database, before the browser creates accounts."""

import os
import subprocess
import sys

from dotenv import dotenv_values

if __name__ == "__main__":
    cfg = dotenv_values(".env")
    env = {
        **os.environ,
        "CC_DATABASE_URL": f"postgresql+psycopg://postgres:{cfg['POSTGRES_PASSWORD']}@127.0.0.1:54928/campus",
    }
    subprocess.run([sys.executable, "-m", "tests.postgres_smoke"], env=env, check=True)
    env = {
        **os.environ,
        "CC_E2E_URL": cfg["CC_ORIGIN"],
        "CC_E2E_EMAIL": cfg["CC_ADMIN_EMAIL"],
        "CC_E2E_PASSWORD": cfg["CC_ADMIN_PASSWORD"],
    }
    subprocess.run([sys.executable, "-m", "tests.browser"], env=env, check=True)
