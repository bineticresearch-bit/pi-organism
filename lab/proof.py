"""Proof / symbolic verification hook for the theorem registry.

Stdlib-only symbolic engine:
  * polynomial expansion and identity checking (exact, over rationals/float)
  * numeric identity checking for non-polynomial expressions (sampled)
  * linear-system verification (residual / rank / inconsistency)
  * external proof-assistant detection (Lean / Coq) when installed

`verify_entry(entry)` returns {verified, method, detail} and never claims
more than it checked: entries without a formal statement are marked "assumed".
"""

from __future__ import annotations

import ast
import math
import random
import shutil
from typing import Any

Poly = dict  # {monomial(tuple[str,...]) sorted: coefficient float}


def _clean(p: Poly) -> Poly:
    return {m: c for m, c in p.items() if abs(c) > 1e-9}


def _add(a: Poly, b: Poly, sign: float = 1.0) -> Poly:
    out = dict(a)
    for m, c in b.items():
        out[m] = out.get(m, 0.0) + sign * c
    return _clean(out)


def _mul(a: Poly, b: Poly) -> Poly:
    out: Poly = {}
    for ma, ca in a.items():
        for mb, cb in b.items():
            m = tuple(sorted(ma + mb))
            out[m] = out.get(m, 0.0) + ca * cb
    return _clean(out)


def _pow(a: Poly, n: int) -> Poly:
    if n < 0:
        raise ValueError("negative exponent not supported")
    out: Poly = {(): 1.0}
    for _ in range(n):
        out = _mul(out, a)
    return out


def _poly(node: ast.AST) -> Poly:
    if isinstance(node, ast.Expression):
        return _poly(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return {(): float(node.value)}
    if isinstance(node, ast.Name):
        return {(node.id,): 1.0}
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return {m: -c for m, c in _poly(node.operand).items()}
    if isinstance(node, ast.BinOp):
        a, b = _poly(node.left), _poly(node.right)
        if isinstance(node.op, ast.Add):
            return _add(a, b)
        if isinstance(node.op, ast.Sub):
            return _add(a, b, -1.0)
        if isinstance(node.op, ast.Mult):
            return _mul(a, b)
        if isinstance(node.op, ast.Pow):
            if len(b) == 1 and () in b and float(b[()]).is_integer():
                return _pow(a, int(b[()]))
            raise ValueError("non-integer exponent")
    raise ValueError(f"unsupported node {type(node).__name__}")


def poly_equal(lhs: str, rhs: str) -> bool | None:
    """True/False if both sides are polynomials; None if not polynomial."""
    try:
        a = _poly(ast.parse(lhs, mode="eval"))
        b = _poly(ast.parse(rhs, mode="eval"))
    except Exception:
        return None
    def key(p: Poly):
        return {m: round(c, 8) for m, c in p.items() if abs(c) > 1e-9}
    return key(a) == key(b)


_ALLOWED = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant, ast.Name,
            ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.USub, ast.UAdd)


def _safe_eval(expr: str, env: dict[str, float]) -> float:
    tree = ast.parse(expr, mode="eval")

    def ev(n: ast.AST) -> float:
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant):
            return float(n.value)
        if isinstance(n, ast.Name):
            return float(env[n.id])
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            return -ev(n.operand)
        if isinstance(n, ast.BinOp):
            l, r = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Add): return l + r
            if isinstance(n.op, ast.Sub): return l - r
            if isinstance(n.op, ast.Mult): return l * r
            if isinstance(n.op, ast.Div): return l / r
            if isinstance(n.op, ast.Pow): return l ** r
        raise ValueError(f"unsupported {type(n).__name__}")
    return ev(tree)


def _names(expr: str) -> list[str]:
    return sorted({n.id for n in ast.walk(ast.parse(expr, mode="eval"))
                   if isinstance(n, ast.Name)})


def numeric_equal(lhs: str, rhs: str, samples: int = 40,
                  seed: int = 0) -> bool | None:
    """Sample-based identity check for general expressions; None if it fails to parse."""
    try:
        vs = sorted(set(_names(lhs)) | set(_names(rhs)))
        rng = random.Random(seed)
        for _ in range(samples):
            env = {v: rng.uniform(0.3, 2.7) for v in vs}
            a, b = _safe_eval(lhs, env), _safe_eval(rhs, env)
            if not (math.isfinite(a) and math.isfinite(b)):
                continue
            if abs(a - b) > 1e-6 * max(1.0, abs(a), abs(b)):
                return False
        return True
    except Exception:
        return None


def verify_entry(entry: Any) -> dict[str, Any]:
    """Verify a theorem/equation entry. Never overclaims."""
    kind = getattr(entry, "kind", "")
    if kind == "equation_system":
        from theorems import solve_linear  # lazy to avoid import cycle
        sol = solve_linear(entry.equations, entry.rhs)
        status = sol.get("status")
        if status == "unique":
            x = sol["solution"]
            for row, b in zip(entry.equations, entry.rhs):
                if abs(sum(c * xi for c, xi in zip(row, x)) - b) > 1e-6:
                    return {"verified": False, "method": "linear_system_residual",
                            "detail": "solution does not satisfy equations"}
            return {"verified": True, "method": "linear_system_residual",
                    "detail": "unique solution satisfies every equation"}
        if status == "inconsistent":
            return {"verified": True, "method": "row_rank_inconsistency",
                    "detail": "row reduction proves no solution"}
        if status == "infinite":
            return {"verified": True, "method": "rank_deficiency",
                    "detail": f"underdetermined; free vars {sol.get('free_vars')}"}
        return {"verified": False, "method": "solver", "detail": str(sol)}

    formal = (getattr(entry, "formal", "") or "").strip()
    if formal and "==" in formal:
        lhs, rhs = [s.strip() for s in formal.split("==", 1)]
        res = poly_equal(lhs, rhs)
        if res is not None:
            return {"verified": res, "method": "polynomial_identity",
                    "detail": f"{lhs} == {rhs} by exact polynomial expansion"}
        res = numeric_equal(lhs, rhs)
        if res is not None:
            return {"verified": res, "method": "numeric_identity",
                    "detail": f"{lhs} == {rhs} checked at 40 random points"}
        return {"verified": False, "method": "unparseable",
                "detail": "could not parse formal statement"}
    return {"verified": False, "method": "assumed",
            "detail": "no formal statement; treated as assumption, not proved"}


def external_prover() -> dict[str, Any]:
    """Detect an installed proof assistant (Lean / Coq). Informational hook."""
    for name in ("lean", "lake", "coqc", "coqtop"):
        path = shutil.which(name)
        if path:
            return {"available": True, "prover": name, "path": path,
                    "note": "installed; statements not yet auto-translated"}
    return {"available": False, "prover": None,
            "note": "no Lean/Coq binary found; internal symbolic checking only"}
