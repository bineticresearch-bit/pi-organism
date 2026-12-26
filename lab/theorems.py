"""Mathematical theorem registry + systems of equations.

- Every theorem carries statement, assumptions, consequences, domain, tags and
  a receipt. The registry is seeded with a small but real core and is
  append-only.
- Systems of equations are first-class entries; linear systems are solved
  exactly (Gaussian elimination) and classified as unique / underdetermined /
  inconsistent.
- `consider(problem)` is the "always considered" hook: every lab cycle calls it
  and attaches the relevant theorems/equation systems to the reasoning record
  (universal theorems are always included).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from dataclasses import dataclass, asdict, field
from typing import Any, Optional

from proof import external_prover, verify_entry

_TOK = re.compile(r"[a-z0-9_]+")


def _tokens(text: str) -> list[str]:
    stop = {"the", "a", "an", "is", "are", "of", "to", "and", "or", "in", "on",
            "for", "with", "that", "this", "it", "be", "as", "at", "by", "we"}
    return [t for t in _TOK.findall(text.lower()) if t not in stop]


def _fp(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()
                          ).hexdigest()[:16]


# --------------------------------------------------------------------------
# Linear system solver
# --------------------------------------------------------------------------
def solve_linear(equations: list[list[float]], rhs: list[float],
                 tol: float = 1e-9) -> dict[str, Any]:
    """Gaussian elimination with partial pivoting.

    Returns classification: unique | infinite | inconsistent, with one
    solution or a particular solution + free-variable count.
    """
    if not equations:
        return {"status": "inconsistent", "reason": "no equations"}
    m = [list(map(float, row)) for row in equations]
    b = list(map(float, rhs))
    n_eq, n_var = len(m), len(m[0])
    if n_var != len(b):
        return {"status": "inconsistent", "reason": "dimension mismatch"}
    row = 0
    pivots: list[int] = []
    for col in range(n_var):
        if row >= n_eq:
            break
        piv = max(range(row, n_eq), key=lambda r: abs(m[r][col]))
        if abs(m[piv][col]) <= tol:
            continue
        m[row], m[piv] = m[piv], m[row]
        b[row], b[piv] = b[piv], b[row]
        pv = m[row][col]
        for c in range(col, n_var):
            m[row][c] /= pv
        b[row] /= pv
        for r in range(n_eq):
            if r != row and abs(m[r][col]) > tol:
                f = m[r][col]
                for c in range(col, n_var):
                    m[r][c] -= f * m[row][c]
                b[r] -= f * b[row]
        pivots.append(col)
        row += 1

    for r in range(n_eq):
        if all(abs(x) <= tol for x in m[r]) and abs(b[r]) > tol:
            return {"status": "inconsistent"}
    if len(pivots) < n_var:
        free = [c for c in range(n_var) if c not in pivots]
        sol = [0.0] * n_var
        return {"status": "infinite", "free_vars": free,
                "particular": [round(x, 8) for x in sol],
                "rank": len(pivots)}
    sol = [0.0] * n_var
    for i, col in enumerate(pivots):
        sol[col] = b[i]
    return {"status": "unique", "solution": [round(x, 8) for x in sol],
            "rank": len(pivots)}


# --------------------------------------------------------------------------
# Registry
# --------------------------------------------------------------------------
@dataclass
class Entry:
    id: str
    kind: str                      # theorem | equation_system
    name: str
    statement: str
    domain: str
    tags: list[str] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)
    consequences: list[str] = field(default_factory=list)
    variables: list[str] = field(default_factory=list)
    equations: list[list[float]] = field(default_factory=list)
    rhs: list[float] = field(default_factory=list)
    status: str = "established"    # established | conjecture
    ts: float = 0.0
    receipt: str = ""
    formal: str = ""
    verification: dict = field(default_factory=dict)


class TheoremRegistry:
    def __init__(self, root: str):
        d = os.path.join(root, "theorems")
        os.makedirs(d, exist_ok=True)
        self.path = os.path.join(d, "entries.jsonl")
        self.entries: list[Entry] = []
        if os.path.exists(self.path):
            with open(self.path) as f:
                for line in f:
                    if line.strip():
                        self.entries.append(Entry(**json.loads(line)))
        if not self.entries:
            self._seed()

    def _add(self, e: Entry) -> Entry:
        e.id = f"{'thm' if e.kind == 'theorem' else 'sys'}-{len(self.entries) + 1:04d}"
        e.ts = time.time()
        e.receipt = _fp({k: v for k, v in asdict(e).items() if k != "receipt"})
        self.entries.append(e)
        with open(self.path, "a") as f:
            f.write(json.dumps(asdict(e), separators=(",", ":")) + "\n")
        return e

    def add_theorem(self, name: str, statement: str, domain: str = "general",
                    tags: Optional[list[str]] = None,
                    assumptions: Optional[list[str]] = None,
                    consequences: Optional[list[str]] = None,
                    status: str = "established", formal: str = "") -> Entry:
        return self._add(Entry(id="", kind="theorem", name=name, statement=statement,
                               domain=domain, tags=tags or [],
                               assumptions=assumptions or [],
                               consequences=consequences or [], status=status,
                               formal=formal))

    def add_system(self, name: str, variables: list[str],
                   equations: list[list[float]], rhs: list[float],
                   statement: str = "", domain: str = "general",
                   tags: Optional[list[str]] = None) -> Entry:
        return self._add(Entry(id="", kind="equation_system", name=name,
                               statement=statement or name, domain=domain,
                               tags=tags or [], variables=variables,
                               equations=equations, rhs=rhs))

    def verify(self, entry_id: str) -> dict[str, Any]:
        for e in self.entries:
            if e.id == entry_id:
                res = verify_entry(e)
                e.verification = res
                self._log_verification(e.id, res)
                return res
        return {"verified": False, "method": "missing", "detail": entry_id}

    def verify_all(self) -> dict[str, dict[str, Any]]:
        return {e.id: self.verify(e.id) for e in self.entries}

    def _log_verification(self, entry_id: str, res: dict[str, Any]) -> None:
        path = os.path.join(os.path.dirname(self.path), "verifications.jsonl")
        with open(path, "a") as f:
            f.write(json.dumps({"entry": entry_id, "ts": time.time(), **res},
                               separators=(",", ":")) + "\n")

    def solve(self, entry_id: str) -> dict[str, Any]:
        for e in self.entries:
            if e.id == entry_id and e.kind == "equation_system":
                return solve_linear(e.equations, e.rhs)
        return {"status": "missing", "error": f"no equation system {entry_id}"}

    def query(self, text: str, k: int = 5) -> list[Entry]:
        q = set(_tokens(text))
        scored = []
        for e in self.entries:
            et = set(_tokens(" ".join([e.name, e.statement, e.domain,
                                       " ".join(e.tags), " ".join(e.consequences)])))
            hit = q.intersection(et)
            score = len(hit) + (0.5 if e.domain in q else 0.0)
            if score > 0:
                scored.append((score, e))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [e for _, e in scored[:k]]

    def consider(self, problem: str) -> dict[str, Any]:
        """Always-considered bundle: relevant + universal entries + prover info."""
        relevant = self.query(problem, k=5)
        universal = [e for e in self.entries
                     if "universal" in e.tags and e not in relevant][:3]
        return {
            "relevant": [{"id": e.id, "kind": e.kind, "name": e.name,
                          "statement": e.statement} for e in relevant],
            "universal": [{"id": e.id, "kind": e.kind, "name": e.name,
                           "statement": e.statement} for e in universal],
            "prover": external_prover(),
            "note": "theorems are always considered before experiments run",
        }

    def _seed(self) -> None:
        self.add_theorem(
            "Square of a Sum",
            "For all a, b: (a + b)^2 = a^2 + 2ab + b^2.",
            domain="algebra", tags=["universal", "algebra"],
            assumptions=["commutative ring"],
            consequences=["expanding squared sums"],
            formal="(a + b)**2 == a**2 + 2*a*b + b**2")
        self.add_theorem(
            "Central Limit Theorem",
            "For i.i.d. variables with finite variance, the sampling "
            "distribution of the mean approaches normality as n grows.",
            domain="statistics", tags=["universal", "evaluation", "ci"],
            assumptions=["independent observations", "finite variance"],
            consequences=["bootstrap/CI reasoning is asymptotically valid"])
        self.add_theorem(
            "Law of Large Numbers",
            "Sample averages converge to the expected value as n increases.",
            domain="statistics", tags=["universal", "evaluation", "seeds"],
            assumptions=["i.i.d. sampling"],
            consequences=["more seeds reduce estimation error"])
        self.add_theorem(
            "Bias-Variance Decomposition",
            "Expected squared error = bias^2 + variance + irreducible noise.",
            domain="learning", tags=["learning", "generalization"],
            assumptions=["squared loss"],
            consequences=["regularization trades bias for variance"])
        self.add_theorem(
            "Perceptron Convergence Theorem",
            "For linearly separable data, the perceptron update converges in "
            "finite steps.",
            domain="learning", tags=["learning", "linear", "plasticity"],
            assumptions=["linear separability", "bounded norm"],
            consequences=["local error-correcting updates can learn linear boundaries"])
        self.add_theorem(
            "Stochastic Gradient Descent Convergence (convex)",
            "With a diminishing step size, SGD converges to a stationary "
            "point for convex smooth objectives under standard assumptions.",
            domain="learning", tags=["learning", "optimization", "plasticity"],
            assumptions=["convexity", "smoothness", "diminishing lr"],
            consequences=["local update rules can reach the optimum"])
        self.add_theorem(
            "Landauer's Principle",
            "Erasure of one bit of information dissipates at least kT ln 2 energy.",
            domain="physics", tags=["efficiency", "energy", "universal"],
            assumptions=["thermodynamic limits"],
            consequences=["energy per update lower bound for irreversible erasure"])
        self.add_system(
            "Energy-per-update budget",
            variables=["E_infer", "E_update", "N_updates"],
            equations=[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]],
            rhs=[1.0, 0.5],
            statement="E_total = E_infer + E_update * N_updates with fixed "
                      "per-inference and per-update costs; solve for component costs.",
            domain="efficiency", tags=["energy", "efficiency", "universal"])
        self.add_system(
            "Least-squares normal equations",
            variables=["w0", "w1"],
            equations=[[2.0, 1.0], [1.0, 2.0]],
            rhs=[3.0, 3.0],
            statement="Normal equations for a two-parameter linear fit.",
            domain="learning", tags=["linear", "equations", "learning"])
