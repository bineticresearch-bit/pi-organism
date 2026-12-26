"""Structured knowledge base: claims linked to experiment evidence + receipts."""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from collections import Counter
from typing import Any, Optional

_STOP = {"the", "a", "an", "is", "are", "of", "to", "and", "or", "in", "on",
         "for", "with", "that", "this", "it", "be", "as", "at", "by"}


def _tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9_]+", text.lower()) if t not in _STOP]


def _fp(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


class KnowledgeBase:
    """Append-only claims store with evidence links and a simple retrieval index."""

    def __init__(self, root: str):
        self.dir = os.path.join(root, "kb")
        os.makedirs(self.dir, exist_ok=True)
        self.path = os.path.join(self.dir, "claims.jsonl")
        self.claims: list[dict[str, Any]] = []
        if os.path.exists(self.path):
            with open(self.path) as f:
                self.claims = [json.loads(l) for l in f if l.strip()]

    def add_claim(self, text: str, status: str = "unknown",
                  evidence: list[str] | None = None,
                  metric: Optional[float] = None,
                  source: str = "") -> dict[str, Any]:
        claim = {
            "id": f"claim-{len(self.claims) + 1:04d}",
            "text": text,
            "status": status,               # supported | refuted | unknown
            "evidence": evidence or [],      # experiment ids
            "metric": metric,
            "source": source,
            "ts": time.time(),
        }
        claim["receipt"] = _fp(json.dumps(claim, sort_keys=True))
        self.claims.append(claim)
        with open(self.path, "a") as f:
            f.write(json.dumps(claim, separators=(",", ":")) + "\n")
        return claim

    def query(self, text: str, k: int = 5) -> list[dict[str, Any]]:
        q = set(_tokens(text))
        if not q:
            return []
        scored = []
        for c in self.claims:
            ct = Counter(_tokens(c["text"]))
            hit = q.intersection(ct)
            if hit:
                scored.append((sum(ct[t] for t in hit) / (len(q) ** 0.5), c))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [c for _, c in scored[:k]]

    def negative_results(self) -> list[dict[str, Any]]:
        return [c for c in self.claims if c["status"] == "refuted"]

    def summary(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for c in self.claims:
            out[c["status"]] = out.get(c["status"], 0) + 1
        return out
