"""Keep only two cumulative integers in the local Windows profile."""
import os
import sqlite3
from pathlib import Path
from typing import NamedTuple


class Totals(NamedTuple):
    tokens: int
    jobs: int


def _totals(increment=None):
    folder = Path(os.environ["LOCALAPPDATA"]) / "PulsePrivate"
    folder.mkdir(exist_ok=True)
    db = sqlite3.connect(folder / "total.sqlite3")
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            # Keep the original token table intact. Old token sums cannot tell
            # us how many jobs ran before job tracking was available.
            db.execute("CREATE TABLE IF NOT EXISTS counter (id INTEGER PRIMARY KEY, tokens INTEGER NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS jobs (id INTEGER PRIMARY KEY, completed INTEGER NOT NULL)")
            db.execute("INSERT OR IGNORE INTO counter VALUES (1, 0)")
            db.execute("INSERT OR IGNORE INTO jobs VALUES (1, 0)")
            if increment is not None:
                db.execute("UPDATE counter SET tokens=tokens+? WHERE id=1", (increment,))
                db.execute("UPDATE jobs SET completed=completed+1 WHERE id=1")
            row = db.execute("SELECT tokens, completed FROM counter JOIN jobs USING(id) WHERE id=1").fetchone()
            return Totals(*row)
    finally:
        db.close()


def totals():
    return _totals()


def record_job(input_tokens, output_tokens):
    for count in (input_tokens, output_tokens):
        if type(count) is not int or count < 0:
            raise ValueError("Expected nonnegative token counts.")
    return _totals(input_tokens + output_tokens)
