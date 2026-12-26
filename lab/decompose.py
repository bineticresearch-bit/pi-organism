"""Challenge decomposition into three levels:

  elementary properties   — atomic quantities/attributes of the challenge
  relational neighbors    — adjacent concepts, contrasts, similar prior work
  higher-order relations  — interactions, dependencies, meta-relations

Works offline (deterministic text analysis + KB retrieval) and can use an LLM
backend to propose a richer structure (parsed from JSON).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from dataclasses import dataclass, asdict, field
from itertools import combinations
from typing import Any, Optional

from kb import KnowledgeBase, _tokens
from llm import extract_json


@dataclass
class Decomposition:
    id: str
    challenge: str
    elementary: list[str] = field(default_factory=list)
    neighbors: list[str] = field(default_factory=list)
    higher_order: list[str] = field(default_factory=list)
    edges: list[dict[str, str]] = field(default_factory=list)  # {from,to,relation}
    source: str = "heuristic"
    ts: float = 0.0
    receipt: str = ""


class Decomposer:
    def __init__(self, root: str, kb: Optional[KnowledgeBase] = None):
        self.dir = os.path.join(root, "decompositions")
        os.makedirs(self.dir, exist_ok=True)
        self.path = os.path.join(self.dir, "decompositions.jsonl")
        self.kb = kb
        self.items: list[Decomposition] = []
        if os.path.exists(self.path):
            with open(self.path) as f:
                for line in f:
                    if line.strip():
                        self.items.append(Decomposition(**json.loads(line)))

    def _save(self, d: Decomposition) -> None:
        self.items.append(d)
        with open(self.path, "a") as f:
            f.write(json.dumps(asdict(d), separators=(",", ":")) + "\n")

    # ---- heuristic decomposition ----------------------------------------
    def _heuristic(self, text: str) -> dict[str, Any]:
        toks = _tokens(text)
        # elementary properties: unique content terms + explicit clauses
        clauses = [c.strip() for c in re.split(r"[,;]| and | with | over ", text)
                   if c.strip()]
        elem: list[str] = []
        for c in clauses:
            if 2 <= len(c) <= 80:
                elem.append(c)
        for t in toks:
            if len(t) > 2 and t not in elem:
                elem.append(t)
        elem = list(dict.fromkeys(elem))[:10]

        # relational neighbors: similar prior claims + contrast terms
        neighbors: list[str] = []
        if self.kb is not None:
            for c in self.kb.query(text, k=5):
                neighbors.append(f"claim:{c['id']} ({c['status']}): {c['text']}")
        for e in elem[:5]:
            neighbors.append(f"contrast(not {e})")
            neighbors.append(f"neighbor({e}, related)")
        neighbors = list(dict.fromkeys(neighbors))[:12]

        # higher-order relations: pairwise interactions + dependency meta-relations
        higher: list[str] = []
        for a, b in combinations(elem[:5], 2):
            higher.append(f"interaction({a}, {b})")
        if len(elem) >= 2:
            higher.append(f"dependency({elem[0]} -> {elem[1]})")
        if elem:
            higher.append(f"meta: measurement_validity({elem[0]})")
        higher = higher[:12]

        edges = []
        for e in elem:
            edges.append({"from": "challenge", "to": e, "relation": "has_property"})
        for n in neighbors[:6]:
            edges.append({"from": "challenge", "to": n, "relation": "relational_neighbor"})
        for h in higher[:6]:
            edges.append({"from": "challenge", "to": h, "relation": "higher_order"})
        return {"elementary": elem, "neighbors": neighbors,
                "higher_order": higher, "edges": edges}

    # ---- LLM decomposition ----------------------------------------------
    def _from_llm(self, backend: Any, text: str) -> Optional[dict[str, Any]]:
        if backend is None:
            return None
        prompt = (
            "Decompose this research challenge into three levels and return ONLY JSON: "
            "{\"elementary\": [atomic properties/quantities], "
            "\"neighbors\": [related concepts, contrasts, adjacent work], "
            "\"higher_order\": [interactions, dependencies, meta-relations]}. "
            f"Challenge: {text}"
        )
        try:
            reply = backend.respond(prompt)
        except Exception:
            return None
        data = extract_json(reply)
        if not isinstance(data, dict):
            return None
        out = {}
        for k in ("elementary", "neighbors", "higher_order"):
            v = data.get(k, [])
            out[k] = [str(x) for x in v][:12] if isinstance(v, list) else []
        out["edges"] = ([{"from": "challenge", "to": x, "relation": "has_property"}
                         for x in out["elementary"]]
                        + [{"from": "challenge", "to": x,
                            "relation": "relational_neighbor"} for x in out["neighbors"]]
                        + [{"from": "challenge", "to": x,
                            "relation": "higher_order"} for x in out["higher_order"]])
        return out

    def decompose(self, text: str, backend: Any = None) -> Decomposition:
        data = self._from_llm(backend, text) if backend is not None else None
        source = "llm" if data else "heuristic"
        data = data or self._heuristic(text)
        d = Decomposition(
            id=f"dec-{len(self.items) + 1:04d}", challenge=text,
            elementary=data["elementary"], neighbors=data["neighbors"],
            higher_order=data["higher_order"], edges=data["edges"],
            source=source, ts=time.time())
        d.receipt = hashlib.sha256(
            json.dumps(asdict(d), sort_keys=True).encode()).hexdigest()[:16]
        self._save(d)
        return d

    def get(self, did: str) -> Optional[Decomposition]:
        return next((d for d in self.items if d.id == did), None)

    def levels(self) -> dict[str, int]:
        return {"elementary": sum(len(d.elementary) for d in self.items),
                "neighbors": sum(len(d.neighbors) for d in self.items),
                "higher_order": sum(len(d.higher_order) for d in self.items)}
