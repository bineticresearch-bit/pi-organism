"""Self-healing: retry/escalation, failure taxonomy, checkpoint/restore, rollback."""

from __future__ import annotations

import json
import os
import time
from typing import Any, Callable


class FailureKind:
    TRANSIENT = "transient"
    TIMEOUT = "timeout"
    LOGIC = "logic"
    SAFETY = "safety"
    BUDGET = "budget"


def classify(exc: Exception) -> str:
    if isinstance(exc, TimeoutError):
        return FailureKind.TIMEOUT
    if isinstance(exc, (PermissionError, RuntimeError)):
        return FailureKind.SAFETY
    if isinstance(exc, (ConnectionError, OSError)):
        return FailureKind.TRANSIENT
    return FailureKind.LOGIC


def with_retry(fn: Callable[..., Any], attempts: int = 3,
               retry_on: tuple[str, ...] = (FailureKind.TRANSIENT,
                                            FailureKind.TIMEOUT),
               backoff: float = 0.01, **kwargs: Any) -> dict[str, Any]:
    last: Exception | None = None
    for i in range(attempts):
        try:
            return {"ok": True, "value": fn(**kwargs), "attempts": i + 1}
        except Exception as e:  # noqa: BLE001
            last = e
            kind = classify(e)
            if kind not in retry_on:
                return {"ok": False, "error": f"{type(e).__name__}: {e}",
                        "kind": kind, "attempts": i + 1}
            time.sleep(backoff * (2 ** i))
    return {"ok": False, "error": f"{type(last).__name__}: {last}",
            "kind": classify(last) if last else "unknown", "attempts": attempts}


class CheckpointStore:
    """Append-only checkpoints of lab state; supports restore + rollback."""

    def __init__(self, root: str):
        self.dir = os.path.join(root, "checkpoints")
        os.makedirs(self.dir, exist_ok=True)
        self.path = os.path.join(self.dir, "checkpoints.jsonl")

    def save(self, state: dict[str, Any]) -> dict[str, Any]:
        rec = {"seq": self.count(), "ts": time.time(), "state": state}
        with open(self.path, "a") as f:
            f.write(json.dumps(rec, separators=(",", ":")) + "\n")
        return rec

    def count(self) -> int:
        if not os.path.exists(self.path):
            return 0
        with open(self.path) as f:
            return sum(1 for l in f if l.strip())

    def latest(self) -> dict[str, Any] | None:
        if not os.path.exists(self.path):
            return None
        with open(self.path) as f:
            lines = [l for l in f if l.strip()]
        return json.loads(lines[-1]) if lines else None

    def restore(self, seq: int) -> dict[str, Any] | None:
        if not os.path.exists(self.path):
            return None
        with open(self.path) as f:
            for line in f:
                if line.strip():
                    rec = json.loads(line)
                    if rec["seq"] == seq:
                        return rec["state"]
        return None

    def rollback(self) -> dict[str, Any] | None:
        """Return the previous checkpoint's state (if any)."""
        if not os.path.exists(self.path):
            return None
        with open(self.path) as f:
            lines = [l for l in f if l.strip()]
        if len(lines) < 2:
            return None
        return json.loads(lines[-2])["state"]
