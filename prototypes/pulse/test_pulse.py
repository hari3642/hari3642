import os
import tempfile
import unittest
from unittest.mock import patch
from counter import total
from publish import updated

class PulseTests(unittest.TestCase):
    def test_total(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, LOCALAPPDATA=d):
            self.assertEqual(total(), 0)
            self.assertEqual(total(10), 10)
            self.assertEqual(total(40), 50)
            self.assertEqual(total(), 50)
            self.assertRaises(ValueError, total, -1)

    def test_only_number_changes(self):
        text = "Intro <!-- pulse-count -->300<!-- /pulse-count --> End"
        self.assertEqual(updated(text, 1500), text.replace("300", "1,500"))
        for bad in ("", text * 2):
            self.assertRaises(ValueError, updated, bad, 1500)
        self.assertRaises(ValueError, updated, text, 10)

if __name__ == "__main__":
    unittest.main()

