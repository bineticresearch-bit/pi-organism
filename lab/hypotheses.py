"""Scientific agency: hypothesis generation, prioritization, stop rule."""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, asdict, field
from typing import Any, Optional

from kb import KnowledgeBase
from llm import extract_json


@dataclass
class Hypothesis:
    id: str
    statement: str
    domain: str
    expected_gain: float        # 0..1 value of resolving it
    cost: float                 # 0..1 resource cost
    prior_confidence: float     # 0..1 how likely already true
    status: str = "open"        # open | testing | supported | refuted
    evidence: list[str] = field(default_factory=list)
    ts: float = 0.0

    def priority(self) -> float:
        uncertainty = 1.0 - abs(2.0 * self.prior_confidence - 1.0)
        return round(self.expected_gain * uncertainty * (1.0 - 0.5 * self.cost), 4)


class HypothesisEngine:
    """Proposes hypotheses from KB gaps, prioritizes, and stops when exhausted."""

    def __init__(self, root: str, kb: KnowledgeBase):
        self.dir = os.path.join(root, "hypotheses")
        os.makedirs(self.dir, exist_ok=True)
        self.path = os.path.join(self.dir, "hypotheses.json")
        self.kb = kb
        self.items: list[Hypothesis] = []
        if os.path.exists(self.path):
            with open(self.path) as f:
                self.items = [Hypothesis(**h) for h in json.load(f)]

    def _save(self) -> None:
        with open(self.path, "w") as f:
            json.dump([asdict(h) for h in self.items], f, indent=2)

    def add(self, statement: str, domain: str, expected_gain: float,
            cost: float, prior_confidence: float) -> Hypothesis:
        h = Hypothesis(id=f"H-{len(self.items) + 1:03d}", statement=statement,
                       domain=domain, expected_gain=expected_gain, cost=cost,
                       prior_confidence=prior_confidence, ts=time.time())
        self.items.append(h)
        self._save()
        return h

    def seed(self) -> None:
        """Seed a small domain backlog if empty."""
        if self.items:
            return
        self.add("A three-factor local plasticity rule improves a linear classifier "
                 "over random init on the toy task", "learning", 0.9, 0.2, 0.5)
        self.add("More seeds shrink the accuracy confidence interval",
                 "evaluation", 0.7, 0.3, 0.5)
        self.add("A tiny model with fewer features matches a larger one on the toy task",
                 "efficiency", 0.5, 0.4, 0.4)

    def from_knowledge_gaps(self) -> list[Hypothesis]:
        """Turn unsupported/refuted claims into new hypotheses."""
        out = []
        for c in self.kb.claims:
            if c["status"] == "unknown":
                out.append(self.add(f"Resolve: {c['text']}", "gap",
                                    0.8, 0.3, 0.5))
            elif c["status"] == "refuted":
                out.append(self.add(f"Find a condition where true: {c['text']}",
                                     "gap", 0.6, 0.4, 0.3))
        return out

    def prioritize(self) -> list[Hypothesis]:
        return sorted([h for h in self.items if h.status == "open"],
                      key=lambda h: h.priority(), reverse=True)

    def next_hypothesis(self) -> Optional[Hypothesis]:
        open_items = self.prioritize()
        return open_items[0] if open_items else None

    def resolve(self, hid: str, status: str, evidence: list[str]) -> None:
        for h in self.items:
            if h.id == hid:
                h.status = status
                h.evidence.extend(evidence)
                self._save()
                return

    def generate(self, backend, n: int = 3) -> list[Hypothesis]:
        """Ask an LLM backend for new hypotheses as JSON; [] on failure/offline."""
        if backend is None:
            return []
        existing = "\n".join(f"- [{h.status}] {h.statement}" for h in self.items)
        claims = "\n".join(f"- [{c['status']}] {c['text']}" for c in self.kb.claims)
        prompt = (
            "You are a research director. Propose new testable hypotheses for a lab "
            "studying local-plasticity learning, evaluation rigor, and efficiency on "
            "toy tasks. Avoid duplicating existing ones. Return ONLY a JSON array of "
            f"{n} objects with keys: statement (str), domain (one of learning, "
            "evaluation, efficiency), expected_gain (0..1), cost (0..1), "
            "prior_confidence (0..1).\n\n"
            f"Existing hypotheses:\n{existing or '(none)'}\n\n"
            f"Claims:\n{claims or '(none)'}\n"
        )
        try:
            reply = backend.respond(prompt)
        except Exception:
            return []
        data = extract_json(reply)
        if not isinstance(data, list):
            return []
        out: list[Hypothesis] = []
        for item in data:
            if not isinstance(item, dict) or not item.get("statement"):
                continue
            domain = str(item.get("domain", "learning"))
            if domain not in ("learning", "evaluation", "efficiency"):
                domain = "learning"
            def clamp(v, default=0.5):
                try:
                    return max(0.0, min(1.0, float(v)))
                except (TypeError, ValueError):
                    return default
            st = str(item["statement"]).strip()
            if any(h.statement == st for h in self.items):
                continue
            out.append(self.add(st, domain, clamp(item.get("expected_gain")),
                                clamp(item.get("cost")),
                                clamp(item.get("prior_confidence"))))
        return out

    def should_stop(self, max_cycles: int, cycles_done: int,
                    stagnant: int = 0, max_stagnant: int = 3) -> bool:
        if cycles_done >= max_cycles or stagnant >= max_stagnant:
            return True
        return not self.prioritize()
