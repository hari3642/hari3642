import sqlite3
import unittest

from pipeline import BATCH, load, report


class ClaimTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        load(self.db, BATCH)

    def test_replay_and_late_arrivals(self):
        expected = [("Auto", 2, 200000), ("Home", 1, 320000)]
        self.assertEqual(report(self.db), expected)
        load(self.db, reversed(BATCH))
        self.assertEqual(report(self.db), expected)

    def test_correction_replaces_snapshot(self):
        load(self.db, [("A", 3, "Auto", 100000)])
        self.assertEqual(report(self.db)[0], ("Auto", 2, 175000))

    def test_invalid_row_rolls_back_batch(self):
        before = report(self.db)
        with self.assertRaises(sqlite3.IntegrityError):
            load(self.db, [("D", 1, "Home", 500), ("E", 1, "Auto", -1)])
        self.assertEqual(report(self.db), before)
