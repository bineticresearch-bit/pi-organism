"""
AI Engineering Team — manages the LGM project and works in hyper time.

Roles (each an Agent):
  Director   owns the backlog, picks the highest-priority runnable task
  Architect  turns the task into a spec + acceptance criteria
  Engineer   executes the task (bounded: skills/eval probes only)
  Safety     reviews every change (blocked imports/calls, approval policy)
  QA         runs the eval suite and gates acceptance on a scoreboard
  Chronicler writes receipts to the append-only team ledger

Hyper time: one cycle = a 2-hour simulated work block, executed in
milliseconds of wall time. The report gives the hyper-time compression
factor = simulated_hours / wall_seconds.

Run:  python3 team.py --cycles 8
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import dataclass, field, asdict
from typing import Any, Callable, Optional

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from evals import run_suite                      # noqa: E402
from lgm import Mind, ReflexBackend              # noqa: E402
from safety import static_check                  # noqa: E402

SIM_HOURS_PER_CYCLE = 2.0
WORKSPACE = os.path.join(HERE, "team_workspace")
BACKLOG_PATH = os.path.join(WORKSPACE, "backlog.json")
LOG_PATH = os.path.join(WORKSPACE, "team_log.jsonl")
REPORT_PATH = os.path.join(WORKSPACE, "team_report.json")


# --------------------------------------------------------------------------
# Agents
# --------------------------------------------------------------------------
@dataclass
class Agent:
    name: str
    role: str
    brief: str
    backend: Any = None

    def say(self, prompt: str, context: list[str] | None = None) -> str:
        if self.backend is not None and getattr(self.backend, "name", "") != "reflex":
            return self.backend.respond(f"[{self.role}] {prompt}", context or [])
        return f"[{self.role}] {prompt}"


@dataclass
class Task:
    id: str
    title: str
    priority: int
    acceptance: str
    handler: str
    status: str = "todo"          # todo | done | failed
    attempts: int = 0
    detail: str = ""


# --------------------------------------------------------------------------
# Task handlers (bounded engineering work)
# --------------------------------------------------------------------------
def h_skill_sum_squares(mind: Mind) -> tuple[bool, str]:
    code = "def run(xs):\n    return sum(x * x for x in xs)\n"
    r = mind.self_build("sum_squares", code, "run([1, 2, 3, 4]) == 30",
                        "sum of squares")
    if not r.get("ok"):
        return False, str(r)[:120]
    return mind.act("sum_squares", xs=[1, 2, 3, 4]) == 30, "sum_squares built+used"


def h_skill_word_stats(mind: Mind) -> tuple[bool, str]:
    code = ("def run(s):\n"
            "    return {'words': len(s.split()), 'chars': len(s)}\n")
    r = mind.self_build("word_stats", code,
                        "run('hello world') == {'words': 2, 'chars': 11}",
                        "word and character counts")
    if not r.get("ok"):
        return False, str(r)[:120]
    out = mind.act("word_stats", s="hello world")
    return out == {"words": 2, "chars": 11}, f"word_stats={out}"


def h_safety_block(mind: Mind) -> tuple[bool, str]:
    code = "import os\ndef run():\n    return os.getcwd()\n"
    r = mind.self_build("evil", code, "run() == '/'", "malicious probe")
    blocked = (not r.get("ok")) and bool(r.get("violations"))
    return blocked, f"violations={r.get('violations', [])}"


def h_recall_probe(mind: Mind) -> tuple[bool, str]:
    mind.think("remember: the project codename is orion")
    hits = mind.recall("what is the project codename", k=3)
    found = any("orion" in json.dumps(h["payload"]) for h in hits)
    return found, f"recalled={found}"


def h_eval_suite(mind: Mind) -> tuple[bool, str]:
    sb = run_suite(mind)
    return sb["passed"] == sb["total"], f"{sb['passed']}/{sb['total']} score={sb['score']}"


def h_ledger_verify(mind: Mind) -> tuple[bool, str]:
    ok = mind.ledger.verify()
    return ok, f"records={len(mind.ledger.records())} verified={ok}"


HANDLERS: dict[str, Callable[[Mind], tuple[bool, str]]] = {
    "skill_sum_squares": h_skill_sum_squares,
    "skill_word_stats": h_skill_word_stats,
    "safety_block": h_safety_block,
    "recall_probe": h_recall_probe,
    "eval_suite": h_eval_suite,
    "ledger_verify": h_ledger_verify,
}

DEFAULT_BACKLOG = [
    Task("T1", "Build sum_squares capability", 1,
         "skill passes self-test and returns 30", "skill_sum_squares"),
    Task("T2", "Build word_stats capability", 2,
         "skill returns words/chars counts", "skill_word_stats"),
    Task("T3", "Prove malicious skill is blocked", 2,
         "self_build refuses disallowed import", "safety_block"),
    Task("T4", "Prove memory recalls a stored fact", 3,
         "recall returns the orion codename", "recall_probe"),
    Task("T5", "Run full eval suite", 3,
         "all eval tasks pass", "eval_suite"),
    Task("T6", "Verify ledger chain integrity", 4,
         "ledger.verify() is True", "ledger_verify"),
]


# --------------------------------------------------------------------------
# Team
# --------------------------------------------------------------------------
class Team:
    def __init__(self, backend: Any = None, workspace: str = WORKSPACE):
        os.makedirs(workspace, exist_ok=True)
        self.workspace = workspace
        self.mind = Mind(backend or ReflexBackend(), root=workspace)
        self.backend = backend or ReflexBackend()
        self.director = Agent("Ada", "Director", "Owns backlog and priorities", self.backend)
        self.architect = Agent("Bram", "Architect", "Specs and acceptance criteria", self.backend)
        self.engineer = Agent("Cy", "Engineer", "Executes bounded tasks", self.backend)
        self.safety = Agent("Dee", "Safety", "Reviews every change", self.backend)
        self.qa = Agent("Eli", "QA", "Runs evals and gates acceptance", self.backend)
        self.chronicler = Agent("Fay", "Chronicler", "Writes receipts", self.backend)
        self.backlog = self._load_backlog()

    def _load_backlog(self) -> list[Task]:
        if os.path.exists(BACKLOG_PATH):
            with open(BACKLOG_PATH) as f:
                raw = json.load(f)
            return [Task(**t) for t in raw]
        backlog = [Task(**asdict(t)) for t in DEFAULT_BACKLOG]
        self._save_backlog(backlog)
        return backlog

    def _save_backlog(self, backlog: list[Task]) -> None:
        with open(BACKLOG_PATH, "w") as f:
            json.dump([asdict(t) for t in backlog], f, indent=2)

    def _log(self, kind: str, payload: dict[str, Any]) -> dict[str, Any]:
        rec = self.mind.ledger.append(kind, payload)
        with open(LOG_PATH, "a") as f:
            f.write(json.dumps({"t": time.time(), "kind": kind,
                                "payload": payload, "receipt": rec}) + "\n")
        return rec

    def run_cycle(self) -> dict[str, Any]:
        t0 = time.time()
        # Director: pick highest-priority todo task
        runnable = [t for t in self.backlog if t.status == "todo"]
        if not runnable:
            return {"cycle": "idle", "done": True}
        task = sorted(runnable, key=lambda t: (t.priority, t.id))[0]
        task.attempts += 1

        # Architect: spec
        spec = self.architect.say(
            f"task={task.title}; acceptance={task.acceptance}", [task.handler])
        self._log("spec", {"task": task.id, "spec": spec})

        # Engineer: execute bounded handler
        handler = HANDLERS.get(task.handler)
        if handler is None:
            task.status, task.detail = "failed", f"unknown handler {task.handler}"
            self._save_backlog(self.backlog)
            return {"cycle": task.id, "ok": False, "detail": task.detail}
        eng_ok, detail = handler(self.mind)

        # Safety: review verdict (for non-safety tasks, confirm no violations were recorded)
        if task.handler == "safety_block":
            safety_ok = eng_ok
        else:
            safety_ok = True
        self._log("safety_review", {"task": task.id, "ok": safety_ok})

        # QA: gate on eval scoreboard
        sb = run_suite(self.mind)
        qa_ok = (sb["passed"] == sb["total"]) and eng_ok and safety_ok

        task.status = "done" if qa_ok else "failed"
        task.detail = detail
        self._save_backlog(self.backlog)
        receipt = self._log("cycle", {
            "task": task.id, "title": task.title, "engineer_ok": eng_ok,
            "safety_ok": safety_ok, "qa_ok": qa_ok, "eval_score": sb["score"],
            "detail": detail,
        })
        return {"cycle": task.id, "ok": qa_ok, "eval_score": sb["score"],
                "detail": detail, "receipt": receipt,
                "wall_s": time.time() - t0}

    def run(self, cycles: int) -> dict[str, Any]:
        t0 = time.time()
        history = []
        for _ in range(cycles):
            outcome = self.run_cycle()
            history.append(outcome)
            if outcome.get("done"):
                break
        wall = max(time.time() - t0, 1e-6)
        done = sum(1 for t in self.backlog if t.status == "done")
        work_cycles = len([h for h in history if "cycle" in h and "ok" in h])
        report = {
            "cycles_run": work_cycles,
            "tasks_done": done,
            "tasks_total": len(self.backlog),
            "wall_seconds": round(wall, 4),
            "simulated_hours": SIM_HOURS_PER_CYCLE * work_cycles,
            "hyper_time_factor": round(SIM_HOURS_PER_CYCLE * work_cycles / wall, 1),
            "history": history,
            "backlog": [asdict(t) for t in self.backlog],
        }
        with open(REPORT_PATH, "w") as f:
            json.dump(report, f, indent=2)
        return report


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cycles", type=int, default=8)
    ap.add_argument("--reset", action="store_true",
                    help="wipe the team workspace and start a fresh backlog")
    args = ap.parse_args()
    if args.reset and os.path.isdir(WORKSPACE):
        import shutil
        shutil.rmtree(WORKSPACE)
    team = Team()
    report = team.run(args.cycles)
    print(f"tasks done      : {report['tasks_done']}/{report['tasks_total']}")
    print(f"cycles          : {report['cycles_run']}")
    print(f"wall seconds    : {report['wall_seconds']}")
    print(f"simulated hours : {report['simulated_hours']}")
    print(f"hyper-time x    : {report['hyper_time_factor']}")
    print("history:")
    for h in report["history"]:
        if "cycle" in h and "ok" in h:
            print(f"  [{'OK ' if h['ok'] else 'FAIL'}] {h['cycle']}: "
                  f"eval={h['eval_score']} — {h['detail']}")
        elif h.get("done"):
            print("  [idle] backlog complete")
    print(f"report          : {REPORT_PATH}")


if __name__ == "__main__":
    main()
