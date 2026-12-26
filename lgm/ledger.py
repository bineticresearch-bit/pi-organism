"""Append-only, hash-chained ledger — the foundation of LGM's memory."""

from __future__ import annotations

import hashlib
import json
import os
import time
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
LEDGER_PATH = os.path.join(HERE, "memory.jsonl")


class Ledger:
    """Append-only JSONL with a hash chain; every record carries a receipt."""

    def __init__(self, path: str = LEDGER_PATH):
        self.path = path
        self._tip = ""
        if os.path.exists(path):
            with open(path) as f:
                lines = [l for l in f if l.strip()]
                if lines:
                    self._tip = json.loads(lines[-1])["final"]

    @staticmethod
    def _fp(data: bytes) -> str:
        return hashlib.sha256(data).hexdigest()[:16]

    def _next_seq(self) -> int:
        if not os.path.exists(self.path):
            return 0
        with open(self.path) as f:
            return sum(1 for l in f if l.strip())

    def append(self, kind: str, payload: dict[str, Any]) -> dict[str, Any]:
        seq = self._next_seq()
        body = {"seq": seq, "kind": kind, "t": time.time(),
                "payload": payload, "prev": self._tip}
        raw = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
        body["final"] = self._fp((self._tip + raw.decode()).encode())
        with open(self.path, "a") as f:
            f.write(json.dumps(body, separators=(",", ":")) + "\n")
        self._tip = body["final"]
        return {"seq": seq, "final": body["final"]}

    def records(self) -> list[dict[str, Any]]:
        if not os.path.exists(self.path):
            return []
        with open(self.path) as f:
            return [json.loads(l) for l in f if l.strip()]

    def tail(self, n: int = 10) -> list[dict[str, Any]]:
        return self.records()[-n:]

    def verify(self) -> bool:
        """Recompute the chain; True iff every record matches its predecessor."""
        tip = ""
        for rec in self.records():
            body = {k: rec[k] for k in ("seq", "kind", "t", "payload", "prev")}
            raw = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
            if self._fp((tip + raw.decode()).encode()) != rec["final"]:
                return False
            if rec["prev"] != tip:
                return False
            tip = rec["final"]
        return True
