"""Exercise the temperature policy with a controllable clock and loopback Ollama."""
import json
import os
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from counter import totals
from job_queue import JobQueue
from thermal import ThermalGuard, ThermalHold, ThermalStop, read_gpu
import pulse_job


class ThermalTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.guard = ThermalGuard(clock=lambda: self.now)

    def sample(self, temp, advance=1):
        self.now += advance
        self.guard.observe({"temp": temp})

    def queue(self, fn):
        q = JobQueue(fn, guard=self.guard)
        q.start()
        self.addCleanup(q.thread.join, 2)
        self.addCleanup(q.close)
        return q

    def cool(self):
        for _ in range(31):
            self.sample(70)

    def test_boundary_and_rebound(self):
        self.assertFalse(self.guard.ready())
        self.sample(79)
        self.assertTrue(self.guard.ready())
        self.sample(80)
        self.assertFalse(self.guard.ready())
        for _ in range(30):
            self.sample(70)
        self.assertEqual(self.guard.status()["remaining"], 1)
        self.sample(71)
        self.assertEqual(self.guard.status()["remaining"], 30)
        self.cool()
        self.assertTrue(self.guard.ready())

    def test_stale_or_invalid_blocks(self):
        for value in (None, 0, -1, float("nan"), "unavailable"):
            self.sample(value)
            self.assertEqual(self.guard.status()["mode"], "sensor")
            self.cool()
        self.now += 6
        self.assertFalse(self.guard.ready())
        self.sample(63)
        self.assertFalse(self.guard.ready())
        self.cool()
        self.assertTrue(self.guard.ready())

    def test_running_work_and_post_job_barrier(self):
        self.sample(64)
        with self.guard.request() as g:
            self.assertFalse(g.ready())
            with self.assertRaises(ThermalHold), g.request():
                self.fail("Two requests entered the same slot")
            self.sample(77)
            g.check()
        self.assertEqual(g.status()["mode"], "checking")
        self.sample(64)
        with g.request():
            self.sample(80)
            g.check()
        self.sample(75)
        self.assertFalse(g.ready())

    def test_inflight_lost_sensor(self):
        self.sample(64)
        with self.assertRaises(ThermalStop), self.guard.request():
            self.guard.observe({})
        self.assertFalse(self.guard.ready())

    def test_guard_waits_for_fresh_reading_between_script_calls(self):
        self.sample(64)
        with self.guard.request():
            pass
        with patch.object(self.guard, "_sampler", threading.current_thread()), \
                patch.object(self.guard._sampled, "wait_for", side_effect=lambda fn, timeout: self.sample(81)) as wait:
            with self.assertRaises(ThermalHold), self.guard.request():
                self.fail("A new job ran before the GPU cooled")
            wait.assert_called_once()
        self.assertEqual(self.guard.status()["mode"], "cooling")

    def test_waiting_and_benchmark_gate(self):
        calls = []
        queue = self.queue(lambda p: calls.append(p) or {"answer": "done", "tokens": 2})
        self.sample(87)
        job = queue.submit("job")
        self.assertFalse(queue.benchmark(lambda: None))
        self.assertFalse(job.future.done())
        self.assertEqual(queue.status()["thermal"]["mode"], "cooling")
        self.cool()
        self.assertEqual(job.future.result(2)["tokens"], 2)
        self.assertEqual(calls, ["job"])

    def test_manual_pause_and_lost_reading(self):
        q = self.queue(lambda p: {"answer": "done", "tokens": 1})
        q.set_paused(True)
        self.sample(90)
        job = q.submit("job")
        self.cool()
        self.assertTrue(q.status()["paused"])
        self.assertFalse(job.future.done())
        self.guard.observe({})
        q.set_paused(False)
        self.assertFalse(q.benchmark(lambda: None))
        self.assertEqual(q.status()["waiting"], 1)
        self.cool()
        self.assertEqual(job.future.result(2)["tokens"], 1)

    def test_sensor_parser(self):
        with patch("thermal.subprocess.check_output",
                   return_value="GeForce GTX, 65, 10, 2115, 4096, P8, [N/A]"):
            sample = read_gpu()
        self.assertEqual(sample["temp"], 65)
        self.assertNotIn("watts", sample)
        with patch("thermal.subprocess.check_output", side_effect=OSError):
            self.assertEqual(read_gpu(), {})

    def test_output_limit_validation(self):
        q = JobQueue(lambda p: None)
        for bad in (0, 513, -2, False, "128"):
            with self.assertRaises(ValueError):
                q.submit("valid", limit=bad)
            with self.assertRaises(ValueError):
                pulse_job.generate("valid", limit=bad)

    def test_interrupt_live_socket_then_recover(self):
        """Block the first response mid-stream. The guard must release it without counting."""
        self.check_interruption(before_headers=False)

    def test_interrupt_while_loading(self):
        """Block before Ollama can send headers. The next request must still work."""
        self.check_interruption(before_headers=True)

    def check_interruption(self, before_headers):
        started, release = threading.Event(), threading.Event()
        received = []

        class FakeOllama(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def chunk(self, data):
                self.wfile.write(b"%x\r\n%s\r\n" % (len(data), data))
                self.wfile.flush()

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                received.append(body)
                if before_headers and len(received) == 1:
                    started.set()
                    release.wait(8)
                    self.close_connection = True
                    return
                self.send_response(200)
                self.send_header("Transfer-Encoding", "chunked")
                self.send_header("Connection", "close")
                self.end_headers()
                self.chunk(b'{"response":"first","done":false}\n')
                if len(received) == 1:
                    started.set()
                    release.wait(8)
                    self.close_connection = True
                    return
                self.chunk(b'{"response":" second","done":true,"prompt_eval_count":4,"eval_count":2}\n')
                self.chunk(b"")

        self.sample(65)
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, LOCALAPPDATA=folder), \
                ThreadingHTTPServer(("127.0.0.1", 0), FakeOllama) as server, \
                patch("pulse_job.gpu", self.guard), patch.object(self.guard, "start"), \
                patch("pulse_job.HTTPConnection", side_effect=lambda host, port, **kw:
                      HTTPConnection(host, server.server_port, **kw)):
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                def execute(prompt, limit):
                    result = pulse_job.generate(prompt, limit=limit)
                    return dict(answer=result["response"], tokens=result["eval_count"]+result["prompt_eval_count"])
                queue = self.queue(execute)
                first = queue.submit("first", limit=128)
                second = queue.submit("second", limit=256)
                self.assertTrue(started.wait(3))
                self.sample(85)
                self.assertIsNone(first.future.result(3))
                self.assertEqual(first.state, "Interrupted")
                self.assertFalse(second.future.done())
                self.assertEqual(totals(), (0, 0))
                self.assertEqual(len(received), 1)
                self.cool()
                self.assertEqual(second.future.result(3)["answer"], "first second")
                self.assertEqual(totals(), (6, 1))
                self.assertEqual([x["options"]["num_predict"] for x in received], [128, 256])
                self.assertTrue(all(x["stream"] for x in received))
            finally:
                release.set()
                server.shutdown()


if __name__ == "__main__":
    unittest.main()
