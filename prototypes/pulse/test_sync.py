"""No real Ollama or GitHub requests. All writes use temporary directories."""
import base64
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from http.client import HTTPConnection
from thermal import ThermalGuard

import pulse_job
import publish
from counter import enable_sync, record_job, state, totals


class FakeGitHub:
    def __init__(self):
        self.readme = ("About me\n<!-- pulse-count -->0<!-- /pulse-count --> | "
                       "<!-- pulse-jobs -->0<!-- /pulse-jobs -->\nFooter")
        self.version = 0
        self.writes = []
        self.user = "hari3642"
        self.can_push = True

    def __call__(self, path, *args, body=None):
        if path == "user":
            return {"login": self.user}
        if path == "repos/hari3642/hari3642":
            return {"permissions": {"push": self.can_push}}
        if path == publish.path + "?ref=main":
            return {"content": base64.b64encode(self.readme.encode()).decode(), "sha": str(self.version)}
        assert path == publish.path and args == ("--method", "PUT", "--input", "-")
        assert body["sha"] == str(self.version) and body["branch"] == "main"
        self.writes.append(body)
        self.readme = base64.b64decode(body["content"]).decode()
        self.version += 1
        return {"commit": {"sha": str(self.version)}}


@unittest.skipUnless(sys.platform == "win32", "GitHub CLI paths on Windows")
class WindowsCliTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "Local").mkdir()
        env = patch.dict(os.environ, {
            "LOCALAPPDATA": str(self.root / "Local"),
            "ProgramFiles": str(self.root / "Program Files"),
            "ProgramW6432": "", "ProgramFiles(x86)": "", "PATH": ""
        })
        env.start()
        self.addCleanup(env.stop)

    def test_start_without_setup_path(self):
        binary = self.root / "Program Files" / "GitHub CLI" / "gh.exe"
        binary.parent.mkdir(parents=True)
        binary.touch()
        result = subprocess.CompletedProcess([], 0, stdout=b'{"login":"test"}')
        with patch("publish.subprocess.run", return_value=result) as run:
            self.assertEqual(publish.gh("user"), {"login": "test"})
        self.assertEqual(run.call_args.args[0], [str(binary), "api", "--hostname", "github.com", "user"])

    def test_user_install_winget_and_custom_path(self):
        for suffix in ("Programs/GitHub CLI", "Microsoft/WinGet/Links", "Custom tools"):
            with self.subTest(suffix=suffix):
                binary = self.root / "Local" / suffix / "gh.exe"
                binary.parent.mkdir(parents=True)
                binary.touch()
                if suffix == "Custom tools":
                    os.environ["PATH"] = "." + os.pathsep + f'"{binary.parent}"'
                self.assertEqual(publish.find_gh(), str(binary))
                binary.unlink()

    def test_retry_after_late_install_and_external_catch_up(self):
        remote = FakeGitHub()
        enable_sync(True)
        record_job(8, 9)
        worker = publish.SyncWorker()
        with patch("publish.subprocess.run") as run:
            worker.tick()
            run.assert_not_called()
        self.assertIn("LinkGitHub.cmd", worker.message)
        self.assertEqual(state().published, (0, 0))
        self.assertEqual(totals(), (17, 1))

        # The server stays open and inherits no new PATH after installation.
        binary = self.root / "Local" / "Programs" / "GitHub CLI" / "gh.exe"
        binary.parent.mkdir(parents=True)
        binary.touch()
        remote.readme = publish.updated(remote.readme, 17, 1)

        def respond(command, **kwargs):
            self.assertEqual(command[:4], [str(binary), "api", "--hostname", "github.com"])
            body = json.loads(kwargs["input"]) if kwargs["input"] else None
            reply = remote(*command[4:], body=body)
            return subprocess.CompletedProcess(command, 0, stdout=json.dumps(reply).encode())

        with patch("publish.subprocess.run", side_effect=respond):
            worker.deadline = 0
            worker.tick()
            self.assertEqual(state().published, (17, 1))
            self.assertEqual(remote.writes, [])
            record_job(4, 6)
            worker.deadline = 0
            worker.tick()
            self.assertEqual(state().published, (27, 2))
            self.assertEqual(len(remote.writes), 1)
            self.assertIn("Up to date", worker.message)


class SyncTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        env = patch.dict(os.environ, LOCALAPPDATA=self.folder.name)
        env.start()
        self.addCleanup(env.stop)
        self.remote = FakeGitHub()
        gh = patch("publish.gh", side_effect=self.remote)
        self.gh = gh.start()
        self.addCleanup(gh.stop)
        self.worker = publish.SyncWorker()

    def test_private_until_connected(self):
        record_job(4, 12)
        self.worker.tick()
        self.gh.assert_not_called()
        with patch("pulse_job.api", return_value={"models": [{"name": "qwen2.5:3b"}]}):
            self.remote.user = "other"
            self.assertRaises(ValueError, publish.connect)
            self.assertFalse(state().enabled)
            self.remote.user = "hari3642"
            self.remote.can_push = False
            self.assertRaises(ValueError, publish.connect)
            self.assertFalse(state().enabled)
            self.remote.can_push = True
            publish.connect()
        self.worker.tick()
        self.assertEqual(state().published, (16, 1))
        enable_sync(False)
        record_job(4, 15)
        self.worker.tick()
        self.assertEqual(len(self.remote.writes), 1)
        self.assertEqual(state().local, (35, 2))

    def test_dashboard_signal_and_idle(self):
        enable_sync(True)
        self.worker.tick()
        self.gh.assert_not_called()
        record_job(3, 17)
        self.worker.tick()
        self.assertIn("Up to date", self.worker.message)
        self.gh.reset_mock()
        self.worker.tick()
        self.gh.assert_not_called()
        self.assertEqual(state().published, (20, 1))

    def test_offline_restart_and_catch_up(self):
        enable_sync(True)
        record_job(3, 7)
        with patch("publish.gh", side_effect=TimeoutError) as offline:
            self.worker.tick()
            record_job(20, 30)
            self.worker.tick()
            self.assertEqual(offline.call_count, 1)
        self.assertIn("Pending", self.worker.message)
        self.assertEqual(state().published, (0, 0))
        publish.SyncWorker().tick()
        self.assertEqual(len(self.remote.writes), 1)
        self.assertEqual(state().published, (60, 2))

    def test_lost_confirmation_does_not_duplicate(self):
        enable_sync(True)
        record_job(12, 5)

        def lost(*args, **kwargs):
            result = self.remote(*args, **kwargs)
            if kwargs.get("body"):
                raise TimeoutError
            return result

        with patch("publish.gh", side_effect=lost):
            self.worker.tick()
        self.assertEqual(state().published, (0, 0))
        publish.SyncWorker().tick()
        self.assertEqual(len(self.remote.writes), 1)
        self.assertEqual(state().published, (17, 1))

    def test_new_job_during_publish(self):
        enable_sync(True)
        record_job(7, 4)

        def concurrent(*args, **kwargs):
            if kwargs.get("body"):
                record_job(2, 7)
            return self.remote(*args, **kwargs)

        with patch("publish.gh", side_effect=concurrent):
            self.worker.tick()
        self.assertEqual(state().published, (11, 1))
        self.assertEqual(state().local, (20, 2))
        self.worker.deadline = 0
        self.worker.tick()
        self.assertEqual(state().published, (20, 2))
        self.assertEqual(len(self.remote.writes), 2)

    def test_conflict_preserves_other_edits(self):
        enable_sync(True)
        record_job(2, 2)

        def conflict(*args, **kwargs):
            if kwargs.get("body"):
                self.remote.readme += "\nAnother edit"
                self.remote.version += 1
                raise subprocess.CalledProcessError(1, "gh", stderr=b"HTTP 409")
            return self.remote(*args, **kwargs)

        with patch("publish.gh", side_effect=conflict):
            self.worker.tick()
        self.assertEqual(state().published, (0, 0))
        self.worker.deadline = 0
        self.worker.tick()
        self.assertTrue(self.remote.readme.endswith("Another edit"))
        self.assertEqual(state().published, (4, 1))

    def test_concurrent_jobs(self):
        enable_sync(True)
        with ThreadPoolExecutor(6) as pool:
            list(pool.map(lambda i: record_job(i, 1), range(20)))
        self.assertEqual(totals(), (210, 20))
        self.worker.tick()
        self.assertEqual(state().published, (210, 20))

    def test_local_ollama_to_profile(self):
        class Local(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if self.path != "/api/generate" or payload["prompt"] != "PRIVATE_INPUT":
                    return self.send_error(400)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"done":true,"prompt_eval_count":11,"eval_count":19,"response":"PRIVATE_OUTPUT"}')

        with ThreadingHTTPServer(("127.0.0.1", 0), Local) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            def redirect_for_test(host, port, **kw):
                self.assertEqual((host, port), ("127.0.0.1", 11434))
                return HTTPConnection(host, server.server_port, **kw)
            guard = ThermalGuard()
            guard.observe({"temp": 55})
            enable_sync(True)
            try:
                with patch("pulse_job.HTTPConnection", side_effect=redirect_for_test), \
                        patch("pulse_job.gpu", guard), patch.object(guard, "start"):
                    self.assertEqual(pulse_job.generate("PRIVATE_INPUT")["response"], "PRIVATE_OUTPUT")
            finally:
                server.shutdown()
        self.worker.tick()
        self.assertEqual(state().published, (30, 1))
        self.assertNotIn("PRIVATE", self.remote.readme)
        self.assertNotIn("PRIVATE", str(self.remote.writes))
        self.assertIn("<!-- pulse-count -->30<!-- /pulse-count -->", self.remote.readme)
        self.assertIn("<!-- pulse-jobs -->1<!-- /pulse-jobs -->", self.remote.readme)

    @unittest.skipUnless(sys.platform == "win32", "Dashboard uses Windows sensors")
    def test_dashboard_notifies_worker(self):
        import monitor
        enable_sync(True)
        response = dict(done=True, prompt_eval_count=5, eval_count=3, response="ok")
        with patch.object(monitor, "sync", self.worker), patch("pulse_job.api", return_value=response):
            monitor.task("example")
        self.assertTrue(self.worker.wake.is_set())
        self.worker.tick()
        self.assertEqual(state().published, (8, 1))


if __name__ == "__main__":
    unittest.main()
