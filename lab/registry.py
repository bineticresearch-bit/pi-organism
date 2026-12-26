"""Experiment registry: every experiment, its config, metrics, artifacts, receipt."""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from dataclasses import dataclass, asdict, field
from typing import Any, Optional


def _fp(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


@dataclass
class Experiment:
    id: str
    hypothesis: str
    config: dict[str, Any]
    seeds: list[float] = field(default_factory=list)
    metrics: list[float] = field(default_factory=list)
    status: str = "created"          # created | running | done | failed
    artifact: str = ""
    parent: Optional[str] = None
    receipt: str = ""
    ts: float = 0.0
    summary: dict[str, Any] = field(default_factory=dict)


class ExperimentRegistry:
    """Append-only JSONL log + current index; safe for concurrent writers."""

    def __init__(self, root: str):
        self.dir = os.path.join(root, "experiments")
        os.makedirs(self.dir, exist_ok=True)
        self.log_path = os.path.join(self.dir, "experiments.jsonl")
        self.index_path = os.path.join(self.dir, "index.json")
        self._lock = threading.Lock()
        self._n = 0
        self._index: dict[str, Experiment] = {}
        if os.path.exists(self.index_path):
            with open(self.index_path) as f:
                raw = json.load(f)
            self._index = {k: Experiment(**v) for k, v in raw.items()}
            self._n = len(self._index)

    def _save(self) -> None:
        with open(self.index_path, "w") as f:
            json.dump({k: asdict(v) for k, v in self._index.items()}, f, indent=2)

    def _log(self, exp: Experiment) -> None:
        with open(self.log_path, "a") as f:
            f.write(json.dumps(asdict(exp), separators=(",", ":")) + "\n")

    def create(self, hypothesis: str, config: dict[str, Any],
               parent: Optional[str] = None) -> Experiment:
        with self._lock:
            self._n += 1
            eid = f"exp-{self._n:04d}"
            exp = Experiment(id=eid, hypothesis=hypothesis, config=config,
                             parent=parent, ts=time.time(),
                             receipt=_fp(eid + hypothesis + json.dumps(config, sort_keys=True)))
            self._index[eid] = exp
            self._save()
            self._log(exp)
            return exp

    def record_result(self, exp_id: str, metrics: list[float],
                      seeds: list[float] | None = None,
                      artifact: str = "", summary: dict[str, Any] | None = None,
                      status: str = "done") -> Experiment:
        with self._lock:
            exp = self._index[exp_id]
            exp.metrics = [float(m) for m in metrics]
            exp.seeds = [float(s) for s in (seeds or list(range(len(metrics))))]
            exp.artifact = artifact
            exp.summary = summary or {}
            exp.status = status
            exp.receipt = _fp(exp.receipt + json.dumps(exp.metrics))
            self._save()
            self._log(exp)
            return exp

    def get(self, exp_id: str) -> Optional[Experiment]:
        return self._index.get(exp_id)

    def all(self) -> list[Experiment]:
        return list(self._index.values())

    def lineage(self, exp_id: str) -> list[str]:
        chain, cur = [], self._index.get(exp_id)
        while cur:
            chain.append(cur.id)
            cur = self._index.get(cur.parent) if cur.parent else None
        return chain

    def verify(self) -> bool:
        if not os.path.exists(self.log_path):
            return True
        last: dict[str, Any] = {}
        with open(self.log_path) as f:
            for line in f:
                if not line.strip():
                    continue
                rec = json.loads(line)
                last[rec["id"]] = rec
        return len(last) > 0
