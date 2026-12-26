"""Observability: run lineage DAG, metrics summary, auto-generated lab notebook."""

from __future__ import annotations

import json
import os
import time
from typing import Any


def lineage_dag(experiments: list[Any]) -> dict[str, Any]:
    nodes = [{"id": e.id, "hypothesis": e.hypothesis, "status": e.status,
              "parent": e.parent, "receipt": e.receipt} for e in experiments]
    edges = [{"from": e.parent, "to": e.id} for e in experiments if e.parent]
    return {"nodes": nodes, "edges": edges}


def metrics_summary(experiments: list[Any]) -> dict[str, Any]:
    done = [e for e in experiments if e.status == "done" and e.metrics]
    out = {"experiments": len(experiments), "done": len(done), "metrics": {}}
    for e in done:
        m = sum(e.metrics) / len(e.metrics)
        out["metrics"][e.id] = {"n": len(e.metrics), "mean": round(m, 4),
                                "receipt": e.receipt}
    return out


def write_lab_notebook(path: str, state: dict[str, Any]) -> str:
    """Generate a markdown lab notebook from KB + registry + hypotheses."""
    lines = ["# Autonomous Lab Notebook", "",
             f"_generated {time.strftime('%Y-%m-%d %H:%M:%S')}_", ""]

    lines.append("## Hypotheses")
    for h in state.get("hypotheses", []):
        lines.append(f"- **{h['id']}** [{h['status']}] {h['statement']} "
                     f"(priority {h.get('priority', '')})")
    lines.append("")

    lines.append("## Experiments")
    for e in state.get("experiments", []):
        lines.append(f"- **{e['id']}** [{e['status']}] {e['hypothesis']}")
        if e.get("metrics"):
            lines.append(f"  - metrics: {e['metrics']}")
        if e.get("summary"):
            lines.append(f"  - summary: {json.dumps(e['summary'])}")
        lines.append(f"  - receipt: `{e.get('receipt', '')}`")
    lines.append("")

    lines.append("## Claims")
    for c in state.get("claims", []):
        lines.append(f"- **{c['id']}** [{c['status']}] {c['text']} "
                     f"— evidence: {c.get('evidence', [])}")
    lines.append("")

    lines.append("## Alerts")
    for a in state.get("alerts", []):
        lines.append(f"- [{a.get('severity')}] {a.get('kind')}: {a.get('detail')}")
    lines.append("")

    with open(path, "w") as f:
        f.write("\n".join(lines))
    return path


def write_json(path: str, obj: Any) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w") as f:
        json.dump(obj, f, indent=2, default=str)
