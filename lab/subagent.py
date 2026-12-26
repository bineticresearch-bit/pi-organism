"""Subagent workers: spawn a role-scoped worker that returns an attributed result.

Jobs: think (LLM or deterministic reasoning), decompose, claim, recall, status.
Every result is appended to the shared organism as `subagent_result`.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import engineer_chat
from claim_pipeline import ClaimPipeline
from llm import detect_backend
from memory_cli import ResearchMemory
from organism import Organism
from reasoning_cli import consider, decompose

DEFAULT_ROOT = os.path.join(HERE, "lab_workspace")

ROLE_PROMPTS = {
    "researcher": "You are a careful research worker. Be concise and concrete.",
    "Ada": "You are Ada, Director: priorities, status, next steps.",
    "Bram": "You are Bram, Architect: specs and acceptance criteria.",
    "Cy": "You are Cy, Engineer: implementation details and experiments.",
    "Dee": "You are Dee, Safety: risks, red lines, containment.",
    "Eli": "You are Eli, QA: metrics, statistics, gates.",
    "Fay": "You are Fay, Chronicler: receipts, provenance, records.",
}


def spawn(role: str, task: str, job: str = "think",
          root: str = DEFAULT_ROOT) -> dict[str, Any]:
    org = Organism(root)
    who = role if role in ROLE_PROMPTS else "researcher"
    result: Any
    if job == "decompose":
        result = decompose(task, root)
    elif job == "claim":
        b = ClaimPipeline(root).submit(task, author=f"subagent:{who}")
        result = {"claim_id": b["claim_id"], "verdict": b["verdict"],
                  "effect": b["public"]["effect"],
                  "replicated": b["replication"]["replicated"]}
    elif job == "recall":
        result = ResearchMemory(root).recall(task)
    elif job == "status":
        st = org.state()
        result = {"organism": st}
    else:  # think
        backend = detect_backend()
        if backend is not None:
            try:
                result = {"text": backend.respond(
                    f"{ROLE_PROMPTS[who]} Task: {task}")}
            except Exception as e:
                result = {"text": f"(backend failed: {e})",
                          "decomposition": decompose(task, root)["elementary"],
                          "theorems": [t["id"] for t in consider(task, root)["relevant"]]}
        else:
            d = decompose(task, root)
            th = consider(task, root)
            result = {
                "text": f"[{who}] offline worker: decomposed into "
                        f"{len(d['elementary'])} elementary, {len(d['neighbors'])} "
                        f"neighbors, {len(d['higher_order'])} higher-order; "
                        f"{len(th['relevant'])} relevant theorem(s).",
                "decomposition": {k: d[k] for k in
                                  ("elementary", "neighbors", "higher_order")},
                "theorems": [t["id"] for t in th["relevant"]],
            }
    ev = org.append("subagent_result", f"subagent:{who}",
                    {"role": who, "job": job, "task": task, "result": result})
    return {"ok": True, "role": who, "job": job, "result": result,
            "receipt": ev["final"], "seq": ev["seq"]}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--role", default="researcher")
    ap.add_argument("--task", required=True)
    ap.add_argument("--job", default="think",
                    choices=["think", "decompose", "claim", "recall", "status"])
    args = ap.parse_args()
    print(json.dumps(spawn(args.role, args.task, args.job, args.root),
                     indent=2, default=str))


if __name__ == "__main__":
    main()
