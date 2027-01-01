import base64
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from counter import record_job, totals
from publish import publish, updated


class PulseTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        env = patch.dict(os.environ, LOCALAPPDATA=self.folder.name)
        env.start()
        self.addCleanup(env.stop)
        self.text = "Intro <!-- pulse-count -->300<!-- /pulse-count --> | <!-- pulse-jobs -->2<!-- /pulse-jobs --> End"

    def test_persist(self):
        self.assertEqual(totals(), (0, 0))
        self.assertEqual(record_job(5, 15), (20, 1))
        self.assertEqual(record_job(20, 40), (80, 2))
        self.assertRaises(ValueError, record_job, 5, -1)
        self.assertEqual(totals(), (80, 2))

    def test_upgrade(self):
        folder = Path(self.folder.name) / "PulsePrivate"
        folder.mkdir()
        db = sqlite3.connect(folder / "total.sqlite3")
        try:
            with db:
                db.execute("CREATE TABLE counter (id INTEGER PRIMARY KEY, tokens INTEGER NOT NULL)")
                db.execute("INSERT INTO counter VALUES (1, 900)")
        finally:
            db.close()
        self.assertEqual(totals(), (900, 0))
        self.assertEqual(record_job(40, 60), (1000, 1))

    def test_profile(self):
        expected = self.text.replace("300", "1,500").replace(">2<", ">3<")
        self.assertEqual(updated(self.text, 1500, 3), expected)
        self.assertEqual(updated(self.text, 300, 3), self.text.replace(">2<", ">3<"))
        for bad in ("", self.text * 2, self.text.split("|")[0]):
            self.assertRaises(ValueError, updated, bad, 1500, 3)
        for values in ((300, 2), (299, 3), (400, 1)):
            self.assertRaises(ValueError, updated, self.text, *values)

    def test_one_confirmed_update(self):
        for _ in range(3):
            record_job(200, 300)
        file = {"sha": "current", "content": base64.b64encode(self.text.encode()).decode()}
        for answer in ("NO", "YES"):
            with patch("publish.gh", side_effect=[{"login": "hari3642"}, file, {}]) as api, \
                    patch("builtins.input", return_value=answer), patch("builtins.print"):
                publish()
                if answer == "NO":
                    self.assertEqual(api.call_count, 2)
                    continue
                self.assertEqual(api.call_count, 3)
                body = api.call_args.kwargs["body"]
                self.assertEqual(body["sha"], file["sha"])
                self.assertEqual(base64.b64decode(body["content"]).decode(), updated(self.text, 1500, 3))

    @unittest.skipUnless(sys.platform == "win32", "Pulse monitors Windows")
    def test_only_completed_tasks_count(self):
        import monitor
        response = dict(done=True, prompt_eval_count=10, eval_count=20, response="OK",
                        eval_duration=1000000000, total_duration=2000000000)
        with patch.object(monitor, "api", return_value=response):
            monitor.test()
            self.assertEqual(monitor.bench["state"], "Complete")
            self.assertEqual(totals(), (0, 0))
        with patch("pulse_job.api", return_value=response):
            monitor.task("example")
        with patch("pulse_job.api", return_value=dict(response, done=False)):
            self.assertRaises(ValueError, monitor.task, "incomplete")
        with patch("pulse_job.api", side_effect=TimeoutError):
            self.assertRaises(TimeoutError, monitor.task, "failed")
        self.assertEqual(totals(), (30, 1))


if __name__ == "__main__":
    unittest.main()
