"""Agent-facing reasoning tools: decompose, theorems, formal verification, solver."""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import asdict

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from decompose import Decomposer
from kb import KnowledgeBase
from proof import numeric_equal, poly_equal
from theorems import TheoremRegistry, solve_linear

DEFAULT_ROOT = os.path.join(HERE, "lab_workspace")


def decompose(text: str, root: str) -> dict:
    kb = KnowledgeBase(root)
    d = Decomposer(root, kb=kb).decompose(text)
    return asdict(d)


def consider(text: str, root: str) -> dict:
    tr = TheoremRegistry(root)
    bundle = tr.consider(text)
    for item in bundle["relevant"]:
        item["verification"] = tr.verify(item["id"])
    return bundle


def verify_formal(lhs: str, rhs: str) -> dict:
    p = poly_equal(lhs, rhs)
    if p is not None:
        return {"verified": p, "method": "polynomial_identity"}
    n = numeric_equal(lhs, rhs)
    return {"verified": bool(n), "method": "numeric_identity" if n is not None
            else "unparseable"}


def solve(equations: list, rhs: list) -> dict:
    return solve_linear(equations, rhs)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--decompose")
    ap.add_argument("--theorems")
    ap.add_argument("--verify-formal", nargs=2, metavar=("LHS", "RHS"))
    ap.add_argument("--solve", help='JSON: {"equations": [[..]], "rhs": [..]}')
    args = ap.parse_args()
    if args.decompose:
        print(json.dumps(decompose(args.decompose, args.root), indent=2, default=str))
    elif args.theorems:
        print(json.dumps(consider(args.theorems, args.root), indent=2, default=str))
    elif args.verify_formal:
        print(json.dumps(verify_formal(args.verify_formal[0],
                                       args.verify_formal[1]), indent=2))
    elif args.solve:
        spec = json.loads(args.solve)
        print(json.dumps(solve(spec["equations"], spec["rhs"]), indent=2))
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
