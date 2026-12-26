"""Recall over the append-only ledger: retrieval + consolidation."""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any

from ledger import Ledger

_STOP = {
    "the", "a", "an", "is", "are", "was", "were", "to", "of", "and", "or",
    "in", "on", "for", "with", "that", "this", "it", "be", "as", "at", "by",
    "i", "you", "we", "my", "your", "me", "do", "does", "what", "how",
}


def _tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9_]+", text.lower()) if t not in _STOP]


def _record_text(rec: dict[str, Any]) -> str:
    p = rec.get("payload", {})
    parts = [str(v) for v in p.values() if isinstance(v, (str, int, float))]
    return " ".join(parts)


class Memory:
    """A retrieval view over the Ledger. The ledger stays append-only."""

    def __init__(self, ledger: Ledger):
        self.ledger = ledger

    def recall(self, query: str, k: int = 5,
               kinds: tuple[str, ...] | None = None) -> list[dict[str, Any]]:
        """Rank past records by token overlap with the query (idf-weighted)."""
        recs = self.ledger.records()
        if kinds:
            recs = [r for r in recs if r.get("kind") in kinds]
        q = set(_tokens(query))
        if not q or not recs:
            return []

        docs = [Counter(_tokens(_record_text(r))) for r in recs]
        df: Counter[str] = Counter()
        for d in docs:
            df.update(set(d))
        n = len(docs)
        idf = {t: math.log(1 + n / (1 + df.get(t, 0))) for t in q}

        scored: list[tuple[float, dict[str, Any]]] = []
        for rec, d in zip(recs, docs):
            hit = q.intersection(d)
            if not hit:
                continue
            score = sum(idf[t] * (1 + math.log(d[t])) for t in hit)
            scored.append((score, rec))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [{"seq": r["seq"], "kind": r["kind"], "score": round(s, 3),
                 "final": r["final"], "payload": r["payload"]}
                for s, r in scored[:k]]

    def consolidate(self, top: int = 10) -> list[tuple[str, int]]:
        """Simple semantic consolidation: most frequent content tokens."""
        c: Counter[str] = Counter()
        for r in self.ledger.records():
            c.update(_tokens(_record_text(r)))
        return c.most_common(top)
