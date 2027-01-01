"""Run a replacement job through local Ollama and share Pulse's counters."""
from functools import partial
from http.client import HTTPConnection, HTTPResponse
import io
import json
import select
import time
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler

from counter import record_job
from thermal import gpu


class LocalOnly(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class _GuardedReader(io.RawIOBase):
    """Poll the temperature guard during silent model loads and stalled streams."""

    def __init__(self, raw, guard):
        self.raw = raw
        self.guard = guard

    def readable(self):
        return True

    def readinto(self, buf):
        deadline = time.monotonic() + 90
        while True:
            self.guard.check()
            if select.select([self.raw], [], [], 0.25)[0]:
                self.guard.check()
                return self.raw.readinto(buf)
            if time.monotonic() >= deadline:
                raise TimeoutError("Ollama stopped responding")

    def close(self):
        self.raw.close()
        super().close()


class _GuardedResponse(HTTPResponse):
    def __init__(self, sock, *args, guard, **kwargs):
        super().__init__(sock, *args, **kwargs)
        # Keep HTTP framing and chunked decoding, including before the first token.
        self.fp = io.BufferedReader(_GuardedReader(self.fp.detach(), guard))


def _generate(data):
    # Keep a reference to this one loopback socket so the sensor thread can
    # request cancellation even while Ollama is loading or evaluating a prompt.
    gpu.start()
    with gpu.request() as guard:
        connection = HTTPConnection("127.0.0.1", 11434, timeout=90)
        connection.response_class = partial(_GuardedResponse, guard=guard)
        try:
            connection.connect()
            guard.attach(connection.sock)
            connection.request("POST", "/api/generate", json.dumps(dict(data, stream=True)),
                               {"Content-Type": "application/json"})
            with connection.getresponse() as response:
                if response.status != 200:
                    raise ValueError("Local generation failed")
                chunks = []
                for line in response:
                    guard.check()
                    if not line.strip():
                        continue
                    part = json.loads(line)
                    if part.get("error"):
                        raise ValueError("Ollama returned a generation error")
                    chunks.append(part.get("response", ""))
                    if part.get("done") is True:
                        part["response"] = "".join(chunks)
                        return part
                raise ValueError("Incomplete Ollama response")
        finally:
            connection.close()


def api(path, data=None):
    if path == "generate":
        return _generate(data)
    request = Request("http://127.0.0.1:11434/api/" + path,
                      json.dumps(data).encode() if data else None,
                      {"Content-Type": "application/json"})
    with build_opener(ProxyHandler({}), LocalOnly()).open(
            request, timeout=90 if data else 4) as response:
        return json.load(response)


def generate(prompt, limit=512):
    """Return the completed Ollama response and count it once."""
    if type(limit) is not int or not 1 <= limit <= 512:
        raise ValueError("Output limit must be between 1 and 512 tokens.")
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("Expected a non-empty prompt.")
    result = api("generate", dict(model="qwen2.5:3b", prompt=prompt,
                                  options={"num_predict": limit}))
    if result.get("error") or result.get("done") is not True or not isinstance(result.get("response"), str):
        raise ValueError("Incomplete Ollama response")
    record_job(result["prompt_eval_count"], result["eval_count"])
    return result
