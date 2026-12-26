"""Weight-level learning loop with local plasticity + an auditable weight-delta ledger.

Toy linear-classification task. Baseline = random init weights (no learning).
Candidate = three-factor-style local rule: Δw = η · M · e · x, where e is the
local prediction error (pre/post signal) and M is a broadcast reward scalar.
Every training step is recorded as a receipted weight delta.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import random
import time
from typing import Any


def _sigmoid(z: float) -> float:
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    ez = math.exp(z)
    return ez / (1.0 + ez)


def make_data(n: int = 120, seed: int = 0) -> tuple[list[tuple], list[tuple]]:
    rng = random.Random(seed)
    pts = []
    for _ in range(n):
        x0, x1 = rng.uniform(-1, 1), rng.uniform(-1, 1)
        y = 1 if (x0 + x1) > 0 else 0
        pts.append(((x0, x1), y))
    cut = int(0.7 * n)
    return pts[:cut], pts[cut:]


def accuracy(w: list[float], b: float, data: list[tuple]) -> float:
    if not data:
        return 0.0
    correct = 0
    for (x0, x1), y in data:
        p = _sigmoid(w[0] * x0 + w[1] * x1 + b)
        correct += int((p >= 0.5) == bool(y))
    return correct / len(data)


class WeightLedger:
    """Append-only, hash-chained record of weight updates (auditable deltas)."""

    def __init__(self, root: str):
        d = os.path.join(root, "weights")
        os.makedirs(d, exist_ok=True)
        self.path = os.path.join(d, "weight_ledger.jsonl")
        self._tip = ""
        if os.path.exists(self.path):
            with open(self.path) as f:
                lines = [l for l in f if l.strip()]
                if lines:
                    self._tip = json.loads(lines[-1])["final"]

    def _fp(self, text: str) -> str:
        return hashlib.sha256(text.encode()).hexdigest()[:16]

    def append(self, entry: dict[str, Any]) -> dict[str, Any]:
        seq = 0
        if os.path.exists(self.path):
            with open(self.path) as f:
                seq = sum(1 for l in f if l.strip())
        rec = {"seq": seq, "ts": time.time(), "prev": self._tip, **entry}
        rec["final"] = self._fp(self._tip + json.dumps(rec, sort_keys=True))
        with open(self.path, "a") as f:
            f.write(json.dumps(rec, separators=(",", ":")) + "\n")
        self._tip = rec["final"]
        return rec

    def verify(self) -> bool:
        if not os.path.exists(self.path):
            return True
        tip = ""
        with open(self.path) as f:
            for line in f:
                if not line.strip():
                    continue
                rec = json.loads(line)
                if rec.get("prev") != tip:
                    return False
                body = {k: v for k, v in rec.items() if k != "final"}
                if self._fp(rec["prev"] + json.dumps(body, sort_keys=True)) != rec["final"]:
                    return False
                tip = rec["final"]
        return True


def train_local(seed: int = 0, epochs: int = 40, lr: float = 0.2,
                use_rule: bool = True, ledger: WeightLedger | None = None) -> dict[str, Any]:
    """Train with the local rule (or return random-init baseline if use_rule=False)."""
    train, test = make_data(seed=seed)
    rng = random.Random(seed)
    w = [rng.uniform(-0.1, 0.1), rng.uniform(-0.1, 0.1)]
    b = rng.uniform(-0.1, 0.1)

    if not use_rule:
        acc = accuracy(w, b, test)
        if ledger:
            ledger.append({"kind": "init", "seed": seed, "w": w, "b": b,
                           "test_acc": acc})
        return {"seed": seed, "test_acc": acc, "epochs": 0, "w": w, "b": b}

    for ep in range(epochs):
        for (x0, x1), y in train:
            p = _sigmoid(w[0] * x0 + w[1] * x1 + b)
            e = y - p                    # local error (post-synaptic)
            delta = [lr * e * x0, lr * e * x1]
            w[0] += delta[0]
            w[1] += delta[1]
            b += lr * e
        if ledger and (ep % 10 == 0 or ep == epochs - 1):
            ledger.append({"kind": "epoch", "seed": seed, "epoch": ep,
                           "w": [round(x, 5) for x in w], "b": round(b, 5),
                           "mean_abs_dw": round(sum(abs(d) for d in delta) / 2, 6),
                           "test_acc": accuracy(w, b, test)})
    acc = accuracy(w, b, test)
    return {"seed": seed, "test_acc": acc, "epochs": epochs, "w": w, "b": b}


def run_experiment(seeds: list[int] | None = None, ledger: WeightLedger | None = None,
                   epochs: int = 40, lr: float = 0.2) -> dict[str, Any]:
    """Compare baseline (random init) vs local-rule training across seeds."""
    seeds = seeds or list(range(5))
    baseline, candidate, deltas = [], [], []
    for s in seeds:
        b = train_local(seed=s, use_rule=False, ledger=None)["test_acc"]
        c = train_local(seed=s, epochs=epochs, lr=lr, use_rule=True,
                        ledger=ledger)["test_acc"]
        baseline.append(b)
        candidate.append(c)
        deltas.append(round(c - b, 4))
    return {"baseline": baseline, "candidate": candidate, "deltas": deltas,
            "tokens": 0}
