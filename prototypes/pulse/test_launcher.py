"""Isolated Windows startup tests. No real startup or desktop links are changed."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

import launcher
import publish
import services
from counter import enable_sync, state
from job_queue import JobQueue


class StartupTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="Pulse test ")
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        env = patch.dict(os.environ, LOCALAPPDATA=str(self.root))
        env.start()
        self.addCleanup(env.stop)

    def test_saved_passphrase_and_closed_failure(self):
        self.assertIsNone(launcher.read_key())
        phrase = secrets.token_hex(14)
        with patch("launcher.getpass.getpass", side_effect=[phrase, phrase]):
            launcher.save_key(launcher.new_key())
        saved = launcher.read_key()
        self.assertTrue(launcher.matches(saved, phrase))
        self.assertFalse(launcher.matches(saved, phrase[:-1]))
        self.assertNotIn(phrase.encode(), saved)
        (launcher.private_dir() / "dashboard.v1").write_bytes(b"short")
        with self.assertRaises(ValueError):
            launcher.read_key()

    @unittest.skipUnless(sys.platform == "win32", "Windows event")
    def test_missing_key_cannot_start_unlocked(self):
        with self.assertRaises(RuntimeError):
            launcher.open_dashboard(True)

    @unittest.skipUnless(sys.platform == "win32", "Windows shortcuts")
    def test_real_shortcuts_in_temporary_folders(self):
        startup, desktop = self.root / "A", self.root / "B"
        startup.mkdir()
        desktop.mkdir()
        for _ in range(2):
            launcher.shortcuts("enable", startup=startup, desktop=desktop)
        self.assertTrue((startup / "Pulse Local AI.lnk").is_file())
        self.assertTrue((desktop / "Open Pulse.lnk").is_file())
        launcher.shortcuts("disable", startup=startup, desktop=desktop)
        self.assertFalse(list(startup.iterdir()))
        self.assertTrue((desktop / "Open Pulse.lnk").is_file())

    def test_enable_retains_password_and_disabled_github(self):
        launcher.save_key(b"x" * 48)
        with patch("launcher.shortcuts") as links, patch("launcher.windowed_python", return_value="pythonw.exe"), \
                patch("launcher.subprocess.Popen") as start, patch("launcher.new_key") as prompt:
            launcher.main("enable")
        prompt.assert_not_called()
        links.assert_called_once_with("enable")
        self.assertEqual(start.call_args.args[0][-1], "background")
        self.assertFalse(state().enabled)
        self.assertEqual(launcher.read_key(), b"x" * 48)

    def test_github_reconnect_honors_offline_and_opt_out(self):
        worker = publish.SyncWorker()
        with patch("publish.check_access", side_effect=[TimeoutError(), None]) as check:
            worker.reconnect()
            worker.tick()
            check.assert_not_called()
            enable_sync(True)
            worker.tick()
            self.assertIn("Pending", worker.message)
            worker.tick()
            self.assertEqual(check.call_count, 1)
            worker.reconnect()
            worker.tick()
            worker.tick()
            self.assertEqual(check.call_count, 2)
            self.assertIn("Up to date", worker.message)
            enable_sync(False)
            worker.reconnect()
            worker.tick()
            self.assertTrue(worker.message.startswith("Off"))
            self.assertEqual(check.call_count, 2)

    def test_start_ollama_local_only(self):
        exe = self.root / "Programs" / "Ollama" / "ollama.exe"
        exe.parent.mkdir(parents=True)
        exe.touch()
        with patch("services.subprocess.Popen") as popen:
            services.start_ollama()
        self.assertEqual(popen.call_args.args[0], [str(exe), "serve"])
        env = popen.call_args.kwargs["env"]
        self.assertEqual(env["OLLAMA_HOST"], "127.0.0.1:11434")
        self.assertEqual(env["OLLAMA_NUM_PARALLEL"], "1")

    def test_ollama_login_grace_then_single_launch(self):
        now = 0
        svc = services.LocalService(clock=lambda: now)
        with patch("services.api", side_effect=OSError) as api, \
                patch("services.port_in_use", return_value=False) as busy, \
                patch("services.start_ollama") as start:
            svc.tick()
            start.assert_not_called()
            now = 12
            busy.return_value = True
            svc.tick()
            start.assert_not_called()
            busy.return_value = False
            start.return_value.poll.return_value = None
            svc.tick()
            now = 125
            svc.tick()
            start.assert_called_once()
            self.assertFalse(svc.ready())
            api.side_effect = None
            api.return_value = {"models": []}
            svc.tick()
            self.assertIn("ollama pull", svc.status["message"])
            api.return_value = {"models": [{"name": services.MODEL}]}
            svc.tick()
            self.assertTrue(svc.ready())
            start.assert_called_once()
            self.assertTrue(all(call.args == ("tags",) for call in api.call_args_list))

    def test_queue_waits_for_service_and_stops_only_when_idle(self):
        svc = services.LocalService()
        run = Mock(return_value={"tokens": 3})
        q = JobQueue(run, available=svc.ready)
        q.start()
        self.addCleanup(q.thread.join, 2)
        self.addCleanup(q.close)
        job = q.submit("private")
        self.assertFalse(q.stop_if_idle())
        self.assertFalse(q.benchmark(lambda: None))
        run.assert_not_called()
        with patch("services.api", return_value={"models": [{"model": services.MODEL}]}):
            svc.tick()
        self.assertEqual(job.future.result(2)["tokens"], 3)
        self.assertTrue(q.stop_if_idle())
        run.assert_called_once()

    @unittest.skipUnless(sys.platform == "win32", "Windowless Windows runtime")
    def test_background_restart_login_reopen_and_stop(self):
        # Run the real HTTP server in pythonw with simulated external services.
        # Endpoints go to a temporary file in place of the web browser.
        phrase = secrets.token_hex(16)
        salt = secrets.token_bytes(16)
        launcher.save_key(salt + launcher.derive(phrase, salt))
        script = """
from pathlib import Path
import os, launcher, monitor, services, publish
def opened(address):
    with open(Path(os.environ['LOCALAPPDATA']) / 'opened', 'a') as out:
        print(address, file=out)
monitor.webbrowser.open = opened
monitor.gpu.start = lambda: None
monitor.gpu.observe({'temp': 60})
monitor.api = lambda *a: {'models': []}
services.api = lambda *a: {'models': [{'name': services.MODEL}]}
services.start_ollama = lambda: None
publish.gh = lambda *a, **k: {}
monitor.jobs.run = lambda p: {'tokens': 2, 'answer': 'test'}
launcher.main('background')
"""
        log = self.root / "opened"
        def address(n):
            end = time.monotonic() + 12
            while time.monotonic() < end:
                if log.exists():
                    lines = log.read_text().splitlines()
                    if len(lines) >= n:
                        return lines[n - 1]
                if child.poll() is not None:
                    self.fail("Background launcher exited too early")
                time.sleep(0.05)
            self.fail("Dashboard did not open")

        def request(path, body=None, token=""):
            headers = {"Content-Type": "application/json", "Authorization": "Bearer " + token}
            data = None if body is None else json.dumps(body).encode()
            with build_opener(ProxyHandler({})).open(Request(url + path, data, headers), timeout=4) as resp:
                return json.load(resp)

        cmd = [str(launcher.windowed_python()), "-E", "-s", "-c", script]
        for index in (1, 3):
            child = subprocess.Popen(cmd, cwd=launcher.ROOT, creationflags=launcher.WINDOWLESS)
            try:
                url = address(index)
                self.assertTrue(url.startswith("http://127.0.0.1:"))
                for path, body in [("/data", None), ("/reconnect", {}), ("/stop", {}),
                                   ("/login", {"code": "invalid"})]:
                    with self.assertRaises(HTTPError) as rejected:
                        request(path, body)
                    self.assertEqual(rejected.exception.code, 401)
                    rejected.exception.close()
                token = request("/login", {"code": phrase})
                self.assertTrue(request("/data", token=token)[2]["ollama"]["ready"])
                request("/reconnect", {}, token)
                subprocess.run(cmd, cwd=launcher.ROOT, check=True, timeout=6, creationflags=launcher.WINDOWLESS)
                self.assertEqual(url, address(index + 1))
                request("/pause", {"paused": True}, token)
                item = request("/jobs", {"prompt": "private"}, token)
                with self.assertRaises(HTTPError) as busy:
                    request("/stop", {}, token)
                self.assertEqual(busy.exception.code, 409)
                busy.exception.close()
                request("/cancel", item, token)
                request("/stop", {}, token)
                self.assertEqual(child.wait(timeout=5), 0)
            finally:
                if child.poll() is None:
                    child.terminate()
                    child.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
