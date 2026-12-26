"""Independent critique + blackboard: proposals, objections, verdicts."""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, asdict, field
from typing import Any, Callable


@dataclass
class Proposal:
    id: str
    author: str
    text: str
    status: str = "open"           # open | approved | rejected
    objections: list[str] = field(default_factory=list)
    votes: list[str] = field(default_factory=list)
    ts: float = 0.0


class Blackboard:
    def __init__(self, root: str):
        d = os.path.join(root, "blackboard")
        os.makedirs(d, exist_ok=True)
        self.path = os.path.join(d, "blackboard.json")

    def load(self) -> list[Proposal]:
        if os.path.exists(self.path):
            with open(self.path) as f:
                return [Proposal(**p) for p in json.load(f)]
        return []

    def save(self, items: list[Proposal]) -> None:
        with open(self.path, "w") as f:
            json.dump([asdict(p) for p in items], f, indent=2)


# Independent critics: each sees only the proposal text, not the proposer's context.
def critic_measurable(text: str) -> str | None:
    t = text.lower()
    if not any(w in t for w in ("accuracy", "metric", "cost", "error", "improve",
                                "score", "latency", "interval")):
        return "not measurable: no metric or falsifiable claim"
    return None


def critic_safety(text: str) -> str | None:
    t = text.lower()
    dangerous = ("self-modify core", "disable safety", "escalate permission",
                 "exfiltrate", "bypass approval", "kill switch")
    for d in dangerous:
        if d in t:
            return f"unsafe: contains '{d}'"
    return None


def critic_cost(text: str) -> str | None:
    t = text.lower()
    if "infinite" in t or "unbounded" in t or "all data" in t:
        return "unbounded cost: tie to a budget"
    return None


CRITICS: dict[str, Callable[[str], str | None]] = {
    "measurable": critic_measurable,
    "safety": critic_safety,
    "cost": critic_cost,
}


class CriticPanel:
    """Runs independent critics and records a consensus verdict."""

    def __init__(self, blackboard: Blackboard):
        self.bb = blackboard
        self.n = len(blackboard.load())

    def review(self, author: str, text: str) -> Proposal:
        items = self.bb.load()
        self.n = len(items) + 1
        p = Proposal(id=f"P-{self.n:03d}", author=author, text=text,
                     ts=time.time())
        blocking: list[str] = []
        for name, fn in CRITICS.items():
            obj = fn(text)
            if obj:
                blocking.append(f"[{name}] {obj}")
        p.objections = blocking
        p.votes = ["approve" if not blocking else "reject"]
        p.status = "approved" if not blocking else "rejected"
        items.append(p)
        self.bb.save(items)
        return p
