"""Goal stack / planner for long-horizon autonomous work.

State: <root>/planner/goals.json (append-only-ish, rewritten atomically).
Every step change is also emitted to the shared organism as a plan event.

CLI:
  python3 planner.py --create "goal" --steps "a,b,c" --priority 3
  python3 planner.py --next
  python3 planner.py --update G-0001 --step S-2 --status done
  python3 planner.py --status
"""

from __future__ import annotations

import argparse
import json
import os
import time
from typing import Any

from organism import Organism

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.join(HERE, "lab_workspace")


class Planner:
    def __init__(self, root: str = DEFAULT_ROOT):
        self.root = root
        self.dir = os.path.join(root, "planner")
        os.makedirs(self.dir, exist_ok=True)
        self.path = os.path.join(self.dir, "goals.json")
        self.org = Organism(root)
        self.goals: list[dict[str, Any]] = self._load()

    def _load(self) -> list[dict[str, Any]]:
        if not os.path.exists(self.path):
            return []
        try:
            with open(self.path) as f:
                return json.load(f)
        except json.JSONDecodeError:
            return []

    def _save(self) -> None:
        tmp = self.path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.goals, f, indent=2)
        os.replace(tmp, self.path)

    def create(self, goal: str, steps: list[str] | None = None,
               priority: int = 5, budget: int = 10,
               actor: str = "planner") -> dict[str, Any]:
        gid = f"G-{len(self.goals) + 1:04d}"
        st = [{"id": f"S-{i + 1}", "title": s.strip(), "status": "open", "note": ""}
              for i, s in enumerate(steps or [goal]) if s.strip()]
        g = {"id": gid, "goal": goal, "priority": priority, "budget": budget,
             "spent": 0, "status": "open", "created": time.time(), "steps": st}
        self.goals.append(g)
        self._save()
        self.org.append("plan_create", actor, {"goal_id": gid, "goal": goal,
                                               "steps": len(st)})
        return g

    def next(self) -> dict[str, Any] | None:
        open_goals = [g for g in self.goals if g["status"] in ("open", "active")]
        open_goals.sort(key=lambda g: (g["priority"], g["created"]))
        for g in open_goals:
            if g["spent"] >= g["budget"]:
                g["status"] = "blocked"
                self._save()
                continue
            for s in g["steps"]:
                if s["status"] == "open":
                    g["status"] = "active"
                    g["spent"] += 1
                    self._save()
                    return {"goal_id": g["id"], "goal": g["goal"],
                            "step_id": s["id"], "step": s["title"],
                            "spent": g["spent"], "budget": g["budget"]}
        return None

    def update(self, goal_id: str, step_id: str | None = None,
               status: str = "done", note: str = "",
               actor: str = "planner") -> dict[str, Any]:
        g = next((x for x in self.goals if x["id"] == goal_id), None)
        if g is None:
            return {"ok": False, "error": f"no goal {goal_id}"}
        if step_id:
            s = next((x for x in g["steps"] if x["id"] == step_id), None)
            if s is None:
                return {"ok": False, "error": f"no step {step_id}"}
            s["status"] = status
            if note:
                s["note"] = note
        else:
            g["status"] = status
        if all(s["status"] == "done" for s in g["steps"]):
            g["status"] = "done"
        self._save()
        self.org.append("plan_update", actor,
                        {"goal_id": goal_id, "step_id": step_id, "status": status})
        return {"ok": True, "goal": g}

    def status(self) -> dict[str, Any]:
        counts = {"open": 0, "active": 0, "done": 0, "blocked": 0}
        for g in self.goals:
            counts[g["status"]] = counts.get(g["status"], 0) + 1
        return {"goals": len(self.goals), "by_status": counts, "items": self.goals}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--create")
    ap.add_argument("--steps", default="")
    ap.add_argument("--priority", type=int, default=5)
    ap.add_argument("--budget", type=int, default=10)
    ap.add_argument("--next", action="store_true")
    ap.add_argument("--update")
    ap.add_argument("--step")
    ap.add_argument("--status", default="done")
    ap.add_argument("--note", default="")
    ap.add_argument("--show", action="store_true")
    args = ap.parse_args()
    p = Planner(args.root)

    if args.create:
        steps = [s for s in args.steps.split(",")] if args.steps else None
        print(json.dumps(p.create(args.create, steps, args.priority, args.budget),
                         indent=2))
    elif args.next:
        print(json.dumps(p.next(), indent=2))
    elif args.update:
        print(json.dumps(p.update(args.update, args.step, args.status, args.note),
                         indent=2))
    else:
        print(json.dumps(p.status(), indent=2))


if __name__ == "__main__":
    main()
