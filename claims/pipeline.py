"""Run with Python 3.9+ using only the standard library."""
import sqlite3

# Each revision replaces the entire claim snapshot. Amounts are cents.
BATCH = [
    ("A", 2, "Auto", 125000),
    ("B", 1, "Home", 320000),
    ("A", 1, "Auto", 90000),  # late arrival
    ("C", 1, "Auto", 75000),
    ("B", 1, "Home", 320000),  # retry
]


def load(db, rows):
    """Apply a batch atomically. The source guarantees immutable revisions."""
    with db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS claims (
                claim_id TEXT PRIMARY KEY NOT NULL,
                revision INTEGER NOT NULL CHECK (revision > 0),
                line TEXT NOT NULL,
                paid_cents INTEGER NOT NULL CHECK (paid_cents >= 0)
            )
        """)
        db.executemany("""
            INSERT INTO claims VALUES (?, ?, ?, ?)
            ON CONFLICT(claim_id) DO UPDATE SET
                revision = excluded.revision,
                line = excluded.line,
                paid_cents = excluded.paid_cents
            WHERE excluded.revision > claims.revision
        """, rows)


def report(db):
    return db.execute("""
        SELECT line, COUNT(*), SUM(paid_cents)
        FROM claims GROUP BY line ORDER BY line
    """).fetchall()


if __name__ == "__main__":
    db = sqlite3.connect(":memory:")
    load(db, BATCH)
    for line, count, cents in report(db):
        print(f"{line}: {count} claims, ${cents / 100:,.2f} paid")
