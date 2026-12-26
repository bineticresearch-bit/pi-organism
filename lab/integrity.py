"""Integrity core: pre-registration + a sealed held-out evaluator.

Pre-registration: the hypothesis, metric, decision rule and seeds are locked
BEFORE the experiment runs, with a receipt. Promotion is only legal against a
valid pre-registration that existed before the run.

Held-out evaluator: owns a sealed dataset (never exposed to the proposer).
Submissions are scored on it; the lab cannot edit or read the split.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import random
import time
from dataclasses import dataclass, asdict, field
from typing import Any, Optional

import stats as S


def _fp(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


# --------------------------------------------------------------------------
# Pre-registration
# --------------------------------------------------------------------------
@dataclass
class PreRegistration:
    id: str
    hypothesis_id: str
    statement: str
    metric: str
    min_effect: float
    alpha: float
    seeds: list[int]
    evaluator: str
    created_at: float
    locked_hash: str = ""


class PreRegistrationStore:
    """Append-only pre-registration ledger; hashes are tamper-evident."""

    def __init__(self, root: str):
        d = os.path.join(root, "prereg")
        os.makedirs(d, exist_ok=True)
        self.path = os.path.join(d, "prereg.jsonl")
        self.items: list[PreRegistration] = []
        if os.path.exists(self.path):
            with open(self.path) as f:
                for line in f:
                    if line.strip():
                        self.items.append(PreRegistration(**json.loads(line)))

    def _hash(self, p: PreRegistration) -> str:
        body = {k: v for k, v in asdict(p).items() if k != "locked_hash"}
        return _fp(json.dumps(body, sort_keys=True))

    def lock(self, hypothesis_id: str, statement: str, metric: str = "heldout_accuracy",
             min_effect: float = 0.05, alpha: float = 0.05,
             seeds: Optional[list[int]] = None,
             evaluator: str = "linear_shift") -> PreRegistration:
        p = PreRegistration(
            id=f"pre-{len(self.items) + 1:04d}", hypothesis_id=hypothesis_id,
            statement=statement, metric=metric, min_effect=min_effect,
            alpha=alpha, seeds=seeds or [0, 1, 2, 3, 4], evaluator=evaluator,
            created_at=time.time())
        p.locked_hash = self._hash(p)
        self.items.append(p)
        with open(self.path, "a") as f:
            f.write(json.dumps(asdict(p), separators=(",", ":")) + "\n")
        return p

    def verify(self, p: PreRegistration) -> bool:
        body = {k: v for k, v in asdict(p).items() if k != "locked_hash"}
        return _fp(json.dumps(body, sort_keys=True)) == p.locked_hash

    def existed_before(self, prereg_id: str, t: float) -> bool:
        for p in self.items:
            if p.id == prereg_id:
                return p.created_at <= t and self.verify(p)
        return False

    def get(self, prereg_id: str) -> Optional[PreRegistration]:
        return next((p for p in self.items if p.id == prereg_id), None)


# --------------------------------------------------------------------------
# Sealed held-out evaluator
# --------------------------------------------------------------------------
class HeldOutEvaluator:
    """Owns a hidden dataset generated from a sealed secret.

    The proposer can only call `score_*`; the split is never returned.
    """

    def __init__(self, root: str, task: str = "linear_shift"):
        d = os.path.join(root, "heldout")
        os.makedirs(d, exist_ok=True)
        self.secret_path = os.path.join(d, ".secret")
        if os.path.exists(self.secret_path):
            with open(self.secret_path) as f:
                self._secret = int(f.read().strip())
        else:
            self._secret = random.SystemRandom().randrange(1, 2**31)
            with open(self.secret_path, "w") as f:
                f.write(str(self._secret))
        self.task = task
        self.calls = 0
        self._data = self._generate()

    def _generate(self) -> list[tuple[tuple[float, float], int]]:
        rng = random.Random(self._secret)
        # boundary rotated relative to the training task => distribution shift
        angle = rng.uniform(0.6, 1.4)
        ca, sa = math.cos(angle), math.sin(angle)
        data = []
        for _ in range(400):
            x0, x1 = rng.uniform(-1, 1), rng.uniform(-1, 1)
            y = 1 if (x0 * ca + x1 * sa) > 0 else 0
            data.append(((x0, x1), y))
        return data

    def score_linear(self, w: list[float], b: float) -> dict[str, Any]:
        self.calls += 1
        correct = 0
        for (x0, x1), y in self._data:
            z = w[0] * x0 + w[1] * x1 + b
            p = 1.0 / (1.0 + math.exp(-z)) if z >= 0 else math.exp(z) / (1.0 + math.exp(z))
            correct += int((p >= 0.5) == bool(y))
        return {"metric": "heldout_accuracy", "value": correct / len(self._data),
                "n": len(self._data), "calls": self.calls}

    def score_predictions(self, preds: list[int]) -> dict[str, Any]:
        self.calls += 1
        correct = sum(int(p == y) for p, (_, y) in zip(preds, self._data))
        return {"metric": "heldout_accuracy", "value": correct / len(self._data),
                "n": len(self._data), "calls": self.calls}

    def info(self) -> dict[str, Any]:
        return {"task": self.task, "n": len(self._data), "calls": self.calls,
                "sealed": True}


# --------------------------------------------------------------------------
# Promotion gate: pre-registration required
# --------------------------------------------------------------------------
def gate_with_prereg(prereg: PreRegistrationStore, prereg_id: str,
                     baseline: list[float], candidate: list[float],
                     run_time: Optional[float] = None) -> dict[str, Any]:
    p = prereg.get(prereg_id)
    if p is None or not prereg.verify(p):
        return {"promote": False, "reason": "no valid pre-registration"}
    if run_time is not None and not prereg.existed_before(prereg_id, run_time):
        return {"promote": False, "reason": "pre-registration did not precede run"}
    cmp = S.compare(baseline, candidate, seed=p.seeds[0] if p.seeds else 0)
    return {**cmp, "min_effect": p.min_effect, "alpha": p.alpha,
            "promote": bool(cmp["significant"] and cmp["effect"] > p.min_effect),
            "reason": "promoted against locked pre-registration"}
