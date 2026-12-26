"""
LGM — Local General Mind (foundation build)
===========================================
A local, self-building cognitive runtime.

Foundation layers now in place:
  ledger.py   append-only, hash-chained memory (auditable, replayable)
  memory.py   recall over the ledger (idf-weighted retrieval + consolidation)
  safety.py   AST static check + sandboxed execution + approval policy
  evals.py    fixed task suite + reproducible scoreboard
  lgm.py      the mind: loop, backends, bounded self-build

Loop: perceive -> recall -> deliberate -> act -> reflect.
Self: a skill registry the mind can AUTHOR, TEST, and REGISTER itself.
"""

from __future__ import annotations

import importlib.util
import json
import os
import sys
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from ledger import Ledger            # noqa: E402
from memory import Memory            # noqa: E402
from safety import ApprovalPolicy, sandbox_run, static_check  # noqa: E402


# --------------------------------------------------------------------------
# Skill registry
# --------------------------------------------------------------------------
class SkillRegistry:
    def __init__(self, manifest_path: str, skills_dir: str):
        self.manifest_path = manifest_path
        self.skills_dir = skills_dir
        self.staging_dir = os.path.join(skills_dir, "_staging")
        os.makedirs(self.skills_dir, exist_ok=True)
        os.makedirs(self.staging_dir, exist_ok=True)
        self.manifest: dict[str, Any] = {"skills": {}}
        if os.path.exists(manifest_path):
            with open(manifest_path) as f:
                self.manifest = json.load(f)

    def _save(self) -> None:
        with open(self.manifest_path, "w") as f:
            json.dump(self.manifest, f, indent=2)

    def load(self, name: str) -> Callable[..., Any]:
        path = os.path.join(self.skills_dir, f"{name}.py")
        spec = importlib.util.spec_from_file_location(f"lgm_skill_{name}", path)
        mod = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(mod)
        return mod.run

    def register(self, name: str, receipt: dict[str, Any],
                 description: str = "", test: str = "") -> None:
        prev = self.manifest["skills"].get(name, {})
        version = int(prev.get("version", 0)) + 1
        self.manifest["skills"][name] = {
            "path": os.path.join(self.skills_dir, f"{name}.py"),
            "description": description,
            "test": test,
            "version": version,
            "receipt": receipt,
            "registered_at": time.time(),
        }
        self._save()

    def names(self) -> list[str]:
        return sorted(self.manifest.get("skills", {}).keys())


# --------------------------------------------------------------------------
# Pluggable model backends
# --------------------------------------------------------------------------
class ReflexBackend:
    name = "reflex"

    def respond(self, prompt: str, context: list[str]) -> str:
        p = prompt.lower()
        skills = ", ".join(context) if context else "(none yet)"
        if "hello" in p or "hi" in p:
            return f"LGM online. Skills available: {skills}. What shall I build?"
        if "who are you" in p:
            return ("I am LGM, a local general-mind seed: append-only memory, "
                    "self-building skills, and a loop that think-act-reflects.")
        return f"[reflex] received: {prompt!r}. Skills: {skills}"


class OllamaBackend:
    name = "ollama"

    def __init__(self, model: str = "llama3.2", url: str = "http://localhost:11434"):
        self.model, self.url = model, url.rstrip("/")

    def respond(self, prompt: str, context: list[str]) -> str:
        import urllib.request
        body = json.dumps({"model": self.model, "prompt": prompt,
                           "stream": False}).encode()
        req = urllib.request.Request(self.url + "/api/generate", data=body,
                                     headers={"content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())["response"]


class BineticBackend:
    name = "binetic"

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.environ.get("BINETIC_API_KEY", "")

    def respond(self, prompt: str, context: list[str]) -> str:
        import urllib.request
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


# --------------------------------------------------------------------------
@dataclass
class Thought:
    prompt: str
    reply: str
    backend: str
    skills: list[str] = field(default_factory=list)
    receipt: dict[str, Any] = field(default_factory=dict)


class Mind:
    def __init__(self, backend: Any = None, root: Optional[str] = None):
        self.root = root or HERE
        os.makedirs(self.root, exist_ok=True)
        self.ledger = Ledger(os.path.join(self.root, "memory.jsonl"))
        self.memory = Memory(self.ledger)
        self.skills = SkillRegistry(os.path.join(self.root, "manifest.json"),
                                    os.path.join(self.root, "skills"))
        self.backend = backend or ReflexBackend()
        self.policy = ApprovalPolicy()

    # -- perceive ----------------------------------------------------------
    def perceive(self, text: str) -> dict[str, Any]:
        return self.ledger.append("perceive", {"text": text})

    # -- recall ------------------------------------------------------------
    def recall(self, query: str, k: int = 5) -> list[dict[str, Any]]:
        return self.memory.recall(query, k=k)

    # -- deliberate --------------------------------------------------------
    def think(self, prompt: str) -> Thought:
        self.perceive(prompt)
        recalled = self.recall(prompt, k=3)
        reply = self.backend.respond(prompt, self.skills.names())
        rec = self.ledger.append("think", {
            "prompt": prompt, "reply": reply, "backend": self.backend.name,
            "recalled": [r["seq"] for r in recalled],
        })
        return Thought(prompt, reply, self.backend.name, self.skills.names(), rec)

    # -- act ---------------------------------------------------------------
    def act(self, skill: str, **kwargs: Any) -> Any:
        fn = self.skills.load(skill)
        out = fn(**kwargs)
        self.ledger.append("act", {"skill": skill, "kwargs": kwargs,
                                   "out": repr(out)[:500]})
        return out

    # -- self-build --------------------------------------------------------
    def self_build(self, name: str, code: str, test: str,
                   description: str = "") -> dict[str, Any]:
        """Static-check -> stage -> sandbox self-test -> register -> receipt."""
        ok, violations = static_check(code)
        if not ok:
            rec = self.ledger.append("self_build", {
                "name": name, "passed": False, "stage": "static",
                "violations": violations, "description": description})
            return {"ok": False, "stage": "static", "violations": violations,
                    "receipt": rec}

        stage = os.path.join(self.skills.staging_dir, f"{name}.py")
        with open(stage, "w") as f:
            f.write(code)
        res = sandbox_run(code, test)
        rec = self.ledger.append("self_build", {
            "name": name, "passed": res["passed"], "stage": "sandbox",
            "stderr": res["stderr"][-300:], "description": description})

        if not res["passed"]:
            return {"ok": False, "stage": "sandbox", "detail": res["stderr"][-300:],
                    "receipt": rec}

        final = os.path.join(self.skills.skills_dir, f"{name}.py")
        os.replace(stage, final)
        self.skills.register(name, rec, description, test)
        self.ledger.append("register", {"name": name, "receipt": rec})
        return {"ok": True, "name": name, "receipt": rec}

    # -- generative self-build --------------------------------------------
    def build_from_description(self, name: str, description: str) -> dict[str, Any]:
        if self.backend.name == "reflex":
            return {"ok": False,
                    "reason": "reflex backend cannot generate code; attach Ollama/Binetic"}
        prompt = (
            "Write a Python module defining run(**kwargs). "
            f"Task: {description}. Use only the standard library and pure functions. "
            "Return a fenced ```python code block, then a line "
            "`TEST: <python expression using run(...) that is True on success>`. "
            "No other text."
        )
        reply = self.backend.respond(prompt, self.skills.names())
        code, test = _parse_skill_reply(reply)
        if not code or not test:
            return {"ok": False, "reason": "could not parse code/test", "raw": reply[:500]}
        return self.self_build(name, code, test, description)

    # -- reflect -----------------------------------------------------------
    def reflect(self) -> list[dict[str, Any]]:
        return self.ledger.tail(8)


def _parse_skill_reply(reply: str) -> tuple[str, str]:
    code, test = "", ""
    if "```" in reply:
        parts = reply.split("```")
        for i in range(1, len(parts), 2):
            block = parts[i]
            if block.startswith("python"):
                block = block[len("python"):]
            if "def run" in block:
                code = block.strip("\n")
                break
    for line in reply.splitlines():
        if line.strip().startswith("TEST:"):
            test = line.split("TEST:", 1)[1].strip()
    return code, test


DEMO_SKILL = '''
def run(xs):
    """Sum of squares — authored by the mind itself as a demo capability."""
    return sum(x * x for x in xs)
'''

if __name__ == "__main__":
    mind = Mind(ReflexBackend())
    print("== think ==")
    t = mind.think("hello, what can you do?")
    print("backend:", t.backend)
    print("reply :", t.reply)

    print("\n== self-build ==")
    r = mind.self_build("sum_squares", DEMO_SKILL,
                        test="run([1, 2, 3, 4]) == 30",
                        description="sum of squares over a list")
    print(json.dumps(r, indent=2))
    if r["ok"]:
        print("act result:", mind.act("sum_squares", xs=[1, 2, 3, 4]))
        print("skills:", mind.skills.names())
    print("\n== reflect (memory tail) ==")
    for rec in mind.reflect():
        print(rec["seq"], rec["kind"], rec["final"])
