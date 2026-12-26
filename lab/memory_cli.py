"""Research memory tools: recall across KB + claims + organism chat; remember."""

from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from kb import KnowledgeBase, _tokens
from organism import Organism

DEFAULT_ROOT = os.path.join(HERE, "lab_workspace")


class ResearchMemory:
    def __init__(self, root: str = DEFAULT_ROOT):
        self.root = root
        self.kb = KnowledgeBase(root)
        self.org = Organism(root)

    def recall(self, query: str, k: int = 6) -> list[dict]:
        q = set(_tokens(query))
        hits: list[dict] = []
        for c in self.kb.query(query, k=k):
            hits.append({"source": "kb", "id": c["id"], "text": c["text"],
                         "status": c["status"], "evidence": c["evidence"]})
        for e in self.org.history(limit=1000, kinds=["chat"]):
            txt = e.get("payload", {}).get("text", "")
            if q and q.intersection(_tokens(txt)):
                hits.append({"source": "organism", "seq": e["seq"],
                             "text": txt[:300], "actor": e["actor"]})
        return hits[:k]

    def remember(self, text: str, status: str = "unknown",
                 evidence: list[str] | None = None) -> dict:
        c = self.kb.add_claim(text, status=status, evidence=evidence or [],
                              source="agent")
        self.org.append("memory_remember", "agent",
                        {"claim_id": c["id"], "text": text, "status": status})
        return c


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--recall")
    ap.add_argument("--remember")
    ap.add_argument("--status", default="unknown")
    ap.add_argument("--k", type=int, default=6)
    ap.add_argument("--claims", action="store_true")
    args = ap.parse_args()
    m = ResearchMemory(args.root)
    if args.recall:
        print(json.dumps(m.recall(args.recall, args.k), indent=2, default=str))
    elif args.remember:
        print(json.dumps(m.remember(args.remember, args.status), indent=2))
    else:
        print(json.dumps({"claims": m.kb.claims, "summary": m.kb.summary()},
                         indent=2))


if __name__ == "__main__":
    main()
