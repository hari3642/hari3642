"""Local aggregate only. No prompts or hardware readings are persisted."""
import os
import sqlite3
from pathlib import Path

def total(increment=0):
    if type(increment) is not int or increment < 0:
        raise ValueError("Invalid increment")
    folder = Path(os.environ["LOCALAPPDATA"]) / "PulsePrivate"
    folder.mkdir(exist_ok=True)
    db = sqlite3.connect(folder / "total.sqlite3")
    try:
        with db:
            db.execute("CREATE TABLE IF NOT EXISTS counter (id INTEGER PRIMARY KEY, tokens INTEGER NOT NULL)")
            db.execute("INSERT OR IGNORE INTO counter VALUES (1, 0)")
            db.execute("UPDATE counter SET tokens=tokens+? WHERE id=1", (increment,))
            return db.execute("SELECT tokens FROM counter WHERE id=1").fetchone()[0]
    finally:
        db.close()

