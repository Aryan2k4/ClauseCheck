"""Explicit demo import into an empty public workspace."""

from dotenv import load_dotenv

from clausecheck.config import Settings
from clausecheck.repository import Database
from clausecheck.services.workflow import seed

if __name__ == "__main__":
    load_dotenv()
    db = Database(Settings.read())
    try:
        print("Fictional revisions added", seed(db))
    finally:
        db.engine.dispose()
