"""Publish only Pulse's cumulative job and token totals, using the local GitHub CLI."""
import argparse
import base64
import json
import os
import re
import sqlite3
import subprocess
import sys
import threading
import time
from pathlib import Path

from counter import acknowledge, enable_sync, state, totals

repo = "hari3642/hari3642"
path = f"repos/{repo}/contents/README.md"


class Current(ValueError):
    """GitHub already has this exact snapshot, including after an interrupted PUT."""


def updated(text, tokens, jobs):
    result = text
    for name, value in (("pulse-count", tokens), ("pulse-jobs", jobs)):
        pattern = re.compile(rf"<!-- {name} -->([0-9][0-9,]*)<!-- /{name} -->")
        matches = pattern.findall(text)
        if len(matches) != 1 or type(value) is not int or value < 0:
            raise ValueError(f"Missing, duplicated or invalid counter: {name}")
        if value < int(matches[0].replace(",", "")):
            raise ValueError(f"Refusing to decrease {name}. Check the reporting PC.")
        result = pattern.sub(f"<!-- {name} -->{value:,}<!-- /{name} -->", result)
    if result == text:
        raise Current("Both public totals are already up to date.")
    return result


def find_gh():
    """Locate the CLI even if Windows Terminal predates its installation."""
    if sys.platform != "win32":
        return "gh"
    # Resolve afresh on each retry. The CLI can be installed while Pulse runs.
    locations = (("ProgramW6432", "GitHub CLI"),
                 ("ProgramFiles", "GitHub CLI"),
                 ("ProgramFiles(x86)", "GitHub CLI"),
                 ("LOCALAPPDATA", "Programs/GitHub CLI"),
                 ("LOCALAPPDATA", "Microsoft/WinGet/Links"))
    folders = [Path(os.environ[key]) / suffix for key, suffix in locations if os.environ.get(key)]
    folders.extend(Path(item.strip('"')) for item in os.get_exec_path() if item)
    for folder in folders:
        exe = folder / "gh.exe"
        if exe.is_absolute() and exe.is_file():
            return str(exe)
    raise FileNotFoundError("GitHub CLI unavailable")


def gh(*args, body=None):
    command = [find_gh(), "api", "--hostname", "github.com", *args]
    result = subprocess.run(command, input=json.dumps(body).encode() if body else b"",
                            capture_output=True, timeout=30, check=True,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                            env={**os.environ, "GH_PROMPT_DISABLED": "1", "GH_NO_UPDATE_NOTIFIER": "1"})
    return json.loads(result.stdout)


def check_owner():
    if gh("user")["login"].lower() != repo.split("/")[0]:
        raise ValueError("Select the hari3642 account with gh auth switch before connecting.")


def check_access():
    check_owner()
    if not gh("repos/" + repo).get("permissions", {}).get("push"):
        raise ValueError("Check GitHub write access using LinkGitHub.cmd.")


def publish(automatic=False):
    status = state()
    if automatic and (not status.enabled or status.local == status.published):
        return False
    check_owner()
    file = gh(path + "?ref=main")
    counts = status.local
    try:
        text = updated(base64.b64decode(file["content"]).decode(), *counts)
    except Current:
        acknowledge(counts)
        return False
    if automatic:
        if not state().enabled:
            return False
    elif input(f"Publish {counts.jobs:,} jobs and {counts.tokens:,} estimated tokens saved "
               f"to github.com/{repo}? Type YES: ") != "YES":
        return False
    # A changed README fails the SHA check. A retry always fetches a fresh copy.
    gh(path, "--method", "PUT", "--input", "-", body=dict(
        branch="main", sha=file["sha"], message="Refresh Pulse job and token totals",
        content=base64.b64encode(text.encode()).decode()))
    acknowledge(counts)
    return True


def connect():
    from pulse_job import api
    try:
        installed = {model["name"] for model in api("tags")["models"]}
    except (OSError, ValueError, KeyError) as error:
        raise ValueError("Open Ollama on this PC, then run Connect.cmd again.") from error
    if "qwen2.5:3b" not in installed:
        raise ValueError("Run ollama pull qwen2.5:3b first.")
    print("Local Ollama is ready. Found qwen2.5:3b.")
    check_access()
    file = gh(path + "?ref=main")
    local = totals()
    try:
        updated(base64.b64decode(file["content"]).decode(), *local)
    except Current:
        acknowledge(local)
    enable_sync(True)
    print("Connected to github.com/" + repo + ". Automatic publishing enabled.")
    print("When Pulse runs, existing and new totals will sync. Disconnect.cmd pauses publishing.")


def problem(error):
    if isinstance(error, FileNotFoundError):
        return "GitHub CLI unavailable. Run LinkGitHub.cmd in the Pulse folder."
    if isinstance(error, subprocess.CalledProcessError):
        info = (error.stderr or b"").lower()
        if b"409" in info:
            return "README changed. Will read the new version."
        if b"429" in info or b"rate limit" in info:
            return "GitHub rate limit reached."
        if b"401" in info or b"403" in info:
            return "Check GitHub login and write access with LinkGitHub.cmd."
    if type(error) is ValueError:
        return str(error)
    return "Check GitHub CLI, network and local database."


errors = (OSError, ValueError, subprocess.SubprocessError, sqlite3.Error, KeyError, TypeError)


class SyncWorker:
    """One writer. A pending snapshot survives restarts without storing individual jobs."""

    def __init__(self):
        self.wake = threading.Event()
        self.recheck = threading.Event()
        self.verify = False
        self.message = "Checking local sync settings"
        self.deadline = 0
        self.failures = 0

    def reconnect(self):
        self.recheck.set()
        self.wake.set()

    def tick(self):
        try:
            if self.recheck.is_set():
                self.recheck.clear()
                self.verify = True
                self.deadline = 0
            status = state()
            if not status.enabled:
                self.message = "Off · run LinkGitHub.cmd to enable"
                self.deadline = self.failures = 0
                return
            if status.local == status.published:
                if self.verify:
                    if time.monotonic() < self.deadline:
                        return
                    self.message = "Checking GitHub access"
                    check_access()
                    self.verify = False
                self.message = f"Up to date · {status.published.jobs:,} jobs on GitHub"
                self.failures = 0
                return
            if time.monotonic() < self.deadline:
                if not self.failures:
                    self.message = "Update queued"
                return
            self.message = "Updating profile"
            publish(automatic=True)
            self.verify = False
            self.failures = 0
            self.deadline = time.monotonic() + 2
            latest = state()
            if not latest.enabled:
                self.message = "Off"
            elif latest.published == latest.local:
                self.message = f"Up to date · {latest.published.jobs:,} jobs on GitHub"
            else:
                self.message = "Update queued"
        except errors as error:
            self.failures += 1
            delay = min(900, 60 * 2 ** min(self.failures - 1, 4))
            self.deadline = time.monotonic() + delay
            self.message = f"Pending · {problem(error)} Retry in up to {delay} s."

    def run(self):
        self.verify = True
        while True:
            self.wake.clear()
            self.tick()
            # Only local SQLite is checked while idle. GitHub gets no idle polling.
            self.wake.wait(3)


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--connect", action="store_true")
    mode.add_argument("--disconnect", action="store_true")
    mode.add_argument("--watch", action="store_true")
    args = parser.parse_args()
    try:
        if args.connect:
            connect()
        elif args.disconnect:
            enable_sync(False)
            print("Automatic publishing paused. Local counting continues.")
        elif args.watch:
            if not state().enabled:
                raise ValueError("Run Connect.cmd first.")
            print("Watching local counters. Press Ctrl+C to stop.")
            SyncWorker().run()
        elif publish():
            print("Profile updated.")
        else:
            print("Profile unchanged.")
    except errors as error:
        print(problem(error))
        sys.exit(1)


if __name__ == "__main__":
    main()
