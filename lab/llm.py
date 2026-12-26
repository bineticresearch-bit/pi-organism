"""Pluggable LLM backends for the lab (offline-safe)."""

from __future__ import annotations

import json
import os
import urllib.request


class Backend:
    name = "none"
    available = False

    def respond(self, prompt: str) -> str:
        raise NotImplementedError


class OllamaBackend(Backend):
    name = "ollama"
    available = True

    def __init__(self, model: str = "llama3.2",
                 url: str = "http://localhost:11434"):
        self.model, self.url = model, url.rstrip("/")

    def respond(self, prompt: str) -> str:
        body = json.dumps({"model": self.model, "prompt": prompt,
                           "stream": False}).encode()
        req = urllib.request.Request(
            self.url + "/api/generate", data=body,
            headers={"content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())["response"]


class BineticBackend(Backend):
    name = "binetic"
    available = True

    def __init__(self, api_key: str | None = None):
        self.api_key = api_key or os.environ.get("BINETIC_API_KEY", "")

    def respond(self, prompt: str) -> str:
        body = json.dumps({
            "model": "binetic-reactive-entity",
            "messages": [{"role": "user", "content": prompt}],
        }).encode()
        req = urllib.request.Request(
            "https://cloud.binetic.ai/v1/chat/completions", data=body,
            headers={"authorization": f"Bearer {self.api_key}",
                     "content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())["choices"][0]["message"]["content"]


def detect_backend() -> Backend:
    """Choose a backend from the environment; never fails offline."""
    which = os.environ.get("LGM_BACKEND", "").lower()
    if which == "ollama":
        return OllamaBackend(os.environ.get("OLLAMA_MODEL", "llama3.2"),
                             os.environ.get("OLLAMA_URL", "http://localhost:11434"))
    if which == "binetic" or (not which and os.environ.get("BINETIC_API_KEY")):
        return BineticBackend()
    return None


def extract_json(text: str) -> object | None:
    """Pull the first JSON array/object out of a model reply."""
    for start, ch in enumerate(text):
        if ch in "[{":
            for end in range(len(text), start, -1):
                if text[end - 1] in "]}":
                    try:
                        return json.loads(text[start:end])
                    except json.JSONDecodeError:
                        continue
    return None
