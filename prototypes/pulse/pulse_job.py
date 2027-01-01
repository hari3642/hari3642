"""Run a replacement job through local Ollama and share Pulse's counters."""
import json
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler

from counter import record_job


class LocalOnly(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def api(path, data=None):
    request = Request("http://127.0.0.1:11434/api/" + path,
                      json.dumps(data).encode() if data else None,
                      {"Content-Type": "application/json"})
    with build_opener(ProxyHandler({}), LocalOnly()).open(
            request, timeout=90 if data else 4) as response:
        return json.load(response)


def generate(prompt):
    """Send one non-streaming request. Return the Ollama response as a dict."""
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("Expected a non-empty prompt.")
    result = api("generate", dict(model="qwen2.5:3b", prompt=prompt, stream=False,
                                  options={"num_predict": 512}))
    if result.get("error") or result.get("done") is not True or not isinstance(result.get("response"), str):
        raise ValueError("Incomplete Ollama response")
    record_job(result["prompt_eval_count"], result["eval_count"])
    return result
