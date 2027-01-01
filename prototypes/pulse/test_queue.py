"""Queue and HTTP checks. No network requests leave this PC."""
import json
import os
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler

from job_queue import JobQueue, QueueFull


def ok(prompt):
    return dict(answer=prompt, tokens=10)


class QueueTests(unittest.TestCase):
    def worker(self, run=ok, **opts):
        queue = JobQueue(run, **opts)
        queue.start()
        self.addCleanup(queue.thread.join, 2)
        self.addCleanup(queue.close)
        return queue

    def test_paused_fifo_capacity_and_cancel(self):
        calls = []
        queue = self.worker(lambda prompt: calls.append(prompt) or ok(prompt), capacity=2)
        queue.set_paused(True)
        first, second = queue.submit("first"), queue.submit("second")
        self.assertRaises(QueueFull, queue.submit, "full")
        self.assertEqual(calls, [])
        self.assertTrue(queue.cancel(second.id))
        self.assertIsNone(second.future.result(1))
        third = queue.submit("third")
        self.assertNotIn("third", str(queue.status()))
        queue.set_paused(False)
        self.assertEqual(third.future.result(2), ok("third"))
        self.assertEqual(queue.answer(first.id), ok("first"))
        self.assertEqual(calls, ["first", "third"])
        self.assertFalse(queue.cancel(first.id))
        queue.clear()
        self.assertIsNone(queue.answer(first.id))

    def test_execution_slot(self):
        started, finish = threading.Event(), threading.Event()
        def slow(prompt):
            started.set()
            finish.wait(3)
            return ok(prompt)
        queue = self.worker(slow)
        one = queue.submit("one")
        self.assertTrue(started.wait(2))
        two = queue.submit("two")
        self.assertFalse(queue.cancel(one.id))
        self.assertFalse(queue.benchmark(lambda: None))
        self.assertEqual(queue.status()["waiting"], 1)
        self.assertFalse(two.future.done())
        finish.set()
        self.assertEqual(two.future.result(2), ok("two"))
        finish.clear()
        self.assertTrue(queue.benchmark(lambda: finish.wait(2)))
        third = queue.submit("third")
        self.assertFalse(third.future.done())
        finish.set()
        self.assertEqual(third.future.result(2), ok("third"))

    def test_failure_and_retention(self):
        def run(prompt):
            if prompt == "error":
                raise TimeoutError("private")
            return ok(prompt)
        queue = self.worker(run, keep=1)
        self.assertRaises(ValueError, queue.submit, "   ")
        bad = queue.submit("error")
        self.assertIsNone(bad.future.result(2))
        self.assertEqual(queue.status()["jobs"][0]["state"], "Failed")
        self.assertNotIn("private", str(queue.status()))
        good = queue.submit("ok")
        self.assertEqual(good.future.result(2), ok("ok"))
        self.assertEqual(len(queue.status()["jobs"]), 1)
        with patch("job_queue.monotonic", return_value=good.finished + 901):
            self.assertIsNone(queue.answer(good.id))

    @unittest.skipUnless(sys.platform == "win32", "Windows monitor")
    def test_authenticated_job_and_background_sync(self):
        import base64
        from contextlib import ExitStack
        import counter
        from publish import SyncWorker
        from test_sync import FakeGitHub
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, LOCALAPPDATA=tmp), ExitStack() as stack:
            import monitor
            counter.enable_sync(True)
            queue = self.worker(monitor.task)
            server = monitor.ThreadingHTTPServer(("127.0.0.1", 0), monitor.Handler)
            host = "127.0.0.1:" + str(server.server_port)
            remote = FakeGitHub()
            sync = SyncWorker()
            stack.enter_context(patch.multiple(monitor, jobs=queue, host=host,
                session="local-test", expires=float("inf"), sync=sync,
                counts=dict(requests=0,input_tokens=0,output_tokens=0,saved_est=0), create=True))
            stack.enter_context(patch("publish.gh", side_effect=remote))
            stack.enter_context(patch("pulse_job.api", return_value=dict(
                done=True, response="PRIVATE_RESPONSE", prompt_eval_count=9, eval_count=7)))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            stack.callback(server.server_close)
            stack.callback(server.shutdown)
            def call(path, body=None, auth=True):
                headers = {"Content-Type": "application/json"}
                if auth:
                    headers["Authorization"] = "Bearer local-test"
                req = Request("http://" + host + path, None if body is None else json.dumps(body).encode(), headers)
                with build_opener(ProxyHandler({})).open(req, timeout=3) as res:
                    return json.load(res)
            with self.assertRaises(HTTPError) as denied:
                call("/jobs", {"prompt": "deny"}, False)
            self.assertEqual(denied.exception.code, 401)
            call("/pause", {"paused": True})
            skip = call("/jobs", {"prompt": "cancel"})
            call("/cancel", skip)
            job = call("/jobs", {"prompt": "PRIVATE_INPUT"})
            self.assertEqual(call("/data")[3]["waiting"], 1)
            call("/pause", {"paused": False})
            self.assertTrue(sync.wake.wait(2))
            with queue.cv:
                self.assertTrue(queue.cv.wait_for(lambda: bool(queue.recent), timeout=2))
            self.assertNotIn("PRIVATE", str(call("/data")))
            route = "/jobs/" + str(job["id"])
            with self.assertRaises(HTTPError) as denied:
                call(route, auth=False)
            self.assertEqual(denied.exception.code, 401)
            self.assertEqual(call(route)["answer"], "PRIVATE_RESPONSE")
            sync.tick()
            self.assertEqual(counter.state().published, (16, 1))
            self.assertNotIn(b"PRIVATE", base64.b64decode(remote.writes[0]["content"]))
            call("/clear", {})
            self.assertEqual(call("/data")[3]["jobs"], [])


if __name__ == "__main__":
    unittest.main()
