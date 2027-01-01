"""Atomic job totals and the last confirmed GitHub snapshot. No job content."""
from contextlib import contextmanager
import os
import sqlite3
from pathlib import Path
from typing import NamedTuple


class Totals(NamedTuple):
    tokens: int
    jobs: int


class State(NamedTuple):
    local: Totals
    enabled: bool
    published: Totals


@contextmanager
def database():
    folder = Path(os.environ["LOCALAPPDATA"]) / "PulsePrivate"
    folder.mkdir(exist_ok=True)
    db = sqlite3.connect(folder / "total.sqlite3", timeout=10)
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            # Keep both original table layouts so an upgrade preserves totals.
            db.execute("CREATE TABLE IF NOT EXISTS counter (id INTEGER PRIMARY KEY, tokens INTEGER NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS jobs (id INTEGER PRIMARY KEY, completed INTEGER NOT NULL)")
            db.execute("""CREATE TABLE IF NOT EXISTS github (
                id INTEGER PRIMARY KEY, enabled INTEGER NOT NULL,
                sent_tokens INTEGER NOT NULL, sent_jobs INTEGER NOT NULL)""")
            db.execute("INSERT OR IGNORE INTO counter VALUES (1, 0)")
            db.execute("INSERT OR IGNORE INTO jobs VALUES (1, 0)")
            db.execute("INSERT OR IGNORE INTO github VALUES (1, 0, 0, 0)")
            yield db
    finally:
        db.close()


def snapshot(db):
    row = db.execute("""SELECT tokens, completed, enabled, sent_tokens, sent_jobs
                        FROM counter JOIN jobs USING(id) JOIN github USING(id)
                        WHERE id=1""").fetchone()
    return State(Totals(*row[:2]), bool(row[2]), Totals(*row[3:]))


def state():
    with database() as db:
        return snapshot(db)


def totals():
    return state().local


def record_job(input_tokens, output_tokens):
    for count in (input_tokens, output_tokens):
        if type(count) is not int or count < 0:
            raise ValueError("Expected nonnegative token counts.")
    with database() as db:
        db.execute("UPDATE counter SET tokens=tokens+? WHERE id=1", (input_tokens + output_tokens,))
        db.execute("UPDATE jobs SET completed=completed+1 WHERE id=1")
        return snapshot(db).local


def enable_sync(enabled):
    with database() as db:
        db.execute("UPDATE github SET enabled=? WHERE id=1", (int(enabled),))


def acknowledge(counts):
    # Only acknowledge the snapshot we actually sent. Jobs can finish during a PUT.
    with database() as db:
        db.execute("""UPDATE github SET sent_tokens=?, sent_jobs=?
                      WHERE id=1 AND sent_tokens<=? AND sent_jobs<=?""",
                   (*counts, *counts))
