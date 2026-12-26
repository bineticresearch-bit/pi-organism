"""Real benchmark suite + external replication split.

Datasets are real and stored as JSON in `datasets/` (stdlib-readable):
  - iris_shift : Iris setosa vs versicolor, petal length/width (100 rows)
  - digits_38  : handwritten digits 3 vs 8, PCA-2D (357 rows)

Each task is split into three disjoint parts:
  train   60%  — the learner may fit on it
  public  20%  — the sealed evaluator scores submissions on it
  private 20%  — the external replication split (never used for promotion)

ExternalReplicator re-scores the frozen baseline/candidate models on the private
split and reports whether the promoted effect replicates.
"""

from __future__ import annotations

import json
import math
import os
import random
from typing import Any

import stats as S

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(HERE, "datasets")
TASKS = {"iris_shift": "iris_shift.json", "digits_38": "digits_38.json"}


def _sigmoid(z: float) -> float:
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    ez = math.exp(z)
    return ez / (1.0 + ez)


class BenchmarkTask:
    def __init__(self, name: str = "iris_shift"):
        if name not in TASKS:
            raise ValueError(f"unknown benchmark task {name!r}; choose {list(TASKS)}")
        self.name = name
        with open(os.path.join(DATA_DIR, TASKS[name])) as f:
            raw = json.load(f)
        self.X = [list(map(float, r)) for r in raw["X"]]
        self.y = [int(v) for v in raw["y"]]
        self.source = raw.get("source", "")
        self._split()

    def _split(self) -> None:
        idx = list(range(len(self.X)))
        rng = random.Random(1234)          # fixed split, independent of model
        rng.shuffle(idx)
        n = len(idx)
        a, b = int(0.6 * n), int(0.8 * n)
        self.train_idx = idx[:a]
        self.public_idx = idx[a:b]
        self.private_idx = idx[b:]

    def _acc(self, idx: list[int], w: list[float], b: float) -> float:
        if not idx:
            return 0.0
        ok = 0
        for i in idx:
            x = self.X[i]
            z = w[0] * x[0] + w[1] * x[1] + b
            p = _sigmoid(z)
            ok += int((p >= 0.5) == bool(self.y[i]))
        return ok / len(idx)

    def train_local(self, seed: int, lr: float = 0.2, epochs: int = 40,
                    use_rule: bool = True) -> tuple[list[float], float]:
        rng = random.Random(seed)
        w = [rng.uniform(-0.1, 0.1), rng.uniform(-0.1, 0.1)]
        b = rng.uniform(-0.1, 0.1)
        if not use_rule:
            return w, b
        for _ in range(epochs):
            for i in self.train_idx:
                x0, x1 = self.X[i]
                p = _sigmoid(w[0] * x0 + w[1] * x1 + b)
                e = self.y[i] - p
                w[0] += lr * e * x0
                w[1] += lr * e * x1
                b += lr * e
        return w, b

    def score_public(self, w: list[float], b: float) -> float:
        return self._acc(self.public_idx, w, b)

    def score_private(self, w: list[float], b: float) -> float:
        return self._acc(self.private_idx, w, b)

    def info(self) -> dict[str, Any]:
        return {"task": self.name, "source": self.source,
                "n_train": len(self.train_idx), "n_public": len(self.public_idx),
                "n_private": len(self.private_idx)}


class BenchmarkEvaluator:
    """Interface compatible with HeldOutEvaluator: sealed public split + fit helpers."""

    def __init__(self, root: str, task: str = "iris_shift"):
        self.task = BenchmarkTask(task)
        self.calls = 0

    def fit_baseline(self, seed: int) -> tuple[list[float], float]:
        return self.task.train_local(seed, use_rule=False)

    def fit_candidate(self, seed: int, lr: float = 0.2, epochs: int = 40,
                      ledger: Any = None) -> tuple[list[float], float]:
        return self.task.train_local(seed, lr=lr, epochs=epochs, use_rule=True)

    def score_linear(self, w: list[float], b: float) -> dict[str, Any]:
        self.calls += 1
        return {"metric": "heldout_accuracy",
                "value": self.task.score_public(w, b),
                "n": len(self.task.public_idx), "calls": self.calls}

    def private_score_linear(self, w: list[float], b: float) -> dict[str, Any]:
        return {"metric": "private_accuracy",
                "value": self.task.score_private(w, b),
                "n": len(self.task.private_idx)}

    def info(self) -> dict[str, Any]:
        return {**self.task.info(), "calls": self.calls, "sealed": True}


class ExternalReplicator:
    """Re-scores frozen models on the private split; independent of promotion."""

    def __init__(self, evaluator: BenchmarkEvaluator):
        self.ev = evaluator

    def replicate(self, baseline_models: list[list[Any]],
                  candidate_models: list[list[Any]],
                  min_effect: float = 0.05, alpha: float = 0.05) -> dict[str, Any]:
        base = [self.ev.private_score_linear(m[0], m[1])["value"]
                for m in baseline_models]
        cand = [self.ev.private_score_linear(m[0], m[1])["value"]
                for m in candidate_models]
        cmp = S.compare(base, cand)
        replicated = bool(cmp["significant"] and cmp["effect"] > min_effect)
        return {"metric": "private_accuracy", "baseline": base,
                "candidate": cand, "effect": cmp["effect"],
                "ci_low": cmp["ci_low"], "ci_high": cmp["ci_high"],
                "replicated": replicated, "min_effect": min_effect,
                "split": "private (external replication)"}
