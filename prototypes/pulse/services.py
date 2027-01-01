"""Recover local Ollama independently of the dashboard, GPU sampler and GitHub."""
import os
from pathlib import Path
import socket
import subprocess
import threading
import time
from http.client import HTTPException
from pulse_job import api

MODEL = "qwen2.5:3b"


def find_ollama():
    locations = [("LOCALAPPDATA", "Programs/Ollama"), ("ProgramFiles", "Ollama"),
                 ("LOCALAPPDATA", "Microsoft/WinGet/Links")]
    folders = [Path(os.environ[k]) / sub for k, sub in locations if os.environ.get(k)]
    folders.extend(Path(item.strip('"')) for item in os.get_exec_path() if item)
    for folder in folders:
        exe = folder / "ollama.exe"
        if exe.is_absolute() and exe.is_file():
            return exe
    raise FileNotFoundError("Ollama executable missing")


def start_ollama():
    exe = find_ollama()
    env = dict(os.environ, OLLAMA_HOST="127.0.0.1:11434",
               OLLAMA_NUM_PARALLEL="1", OLLAMA_MAX_LOADED_MODELS="1")
    return subprocess.Popen([str(exe), "serve"], env=env, cwd=exe.parent,
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def port_in_use():
    try:
        with socket.create_connection(("127.0.0.1", 11434), timeout=1):
            return True
    except ConnectionRefusedError:
        return False
    except OSError:
        return True  # A timeout is not proof the port is free.


class LocalService:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.retry_at = clock() + 10  # Let the Windows Ollama app start first.
        self.process = None
        self.wake = threading.Event()
        self.status = {"ready": False, "message": "Checking Ollama and Qwen"}

    def ready(self):
        return self.status["ready"]

    def tick(self):
        try:
            models = api("tags")["models"]
            found = any(m.get("name") == MODEL or m.get("model") == MODEL for m in models)
        except (OSError, HTTPException, ValueError, KeyError, AttributeError, TypeError):
            self.status = {"ready": False, "message": self.recover()}
            return
        self.status = {"ready": found, "message": (
            "Connected · Qwen 2.5 3B installed" if found else
            "Connected · Missing Qwen. Run ollama pull qwen2.5:3b in PowerShell.")}

    def recover(self):
        if port_in_use():
            return "Waiting for the Ollama API on port 11434"
        if self.process is not None and self.process.poll() is None:
            return "Waiting for Ollama to finish starting"
        if self.clock() < self.retry_at:
            return "Waiting for Ollama · retrying automatically"
        self.retry_at = self.clock() + 60
        try:
            self.process = start_ollama()
            return "Starting local Ollama"
        except FileNotFoundError:
            return "Ollama missing · open the Ollama app and select Reconnect"
        except OSError:
            return "Could not start Ollama · open the app and select Reconnect"

    def run(self):
        while True:
            if self.wake.is_set():
                self.wake.clear()
                self.retry_at = 0
            self.tick()
            self.wake.wait(15 if self.ready() else 3)
