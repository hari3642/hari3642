import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import RoutingRule, choose_queue

class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.rules = [
            RoutingRule("other", "low", frozenset({"refund"}), 20),
            RoutingRule("urgent", "high", frozenset({"refund"}), 10),
            RoutingRule("shipping", "fulfillment", frozenset({"shipping"}), 10),
        ]

    def test_casefold(self):
        self.assertEqual(choose_queue(" SHIPPING ", self.rules), "fulfillment")

    def test_priority(self):
        self.assertEqual(choose_queue("refund", self.rules), "high")

    def test_fallback(self):
        self.assertEqual(choose_queue("unknown", self.rules), "general")

    def test_invalid_type(self):
        with self.assertRaises(TypeError):
            choose_queue(None, self.rules)

if __name__ == "__main__":
    unittest.main()
