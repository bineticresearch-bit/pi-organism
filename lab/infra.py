"""Infrastructure evolution agent.

Assesses the lab's AI infrastructure, proposes goals for gaps, applies safe
reversible actions, re-runs the self-check, and records an attributed receipt
in the organism. This is the "agent that evolves the AI infrastructure" loop.

CLI:
  python3 infra.py --assess
  python3 infra.py --propose
  python3 infra.py --evolve [--dry-run]
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
DEFAULT_ROOT = os.path.join(HERE, "lab_workspace")

PLUGINS_DIR = os.path.join(REPO, "pi-fork", "extensions", "lab-core", "plugins")
EXPECTED_PLUGINS = ["memory", "reasoning", "planner", "subagents", "approvals",
                    "web", "evolve"]
EXPECTED_MODULES = [
    "lab.py", "integrity.py", "benchmarks.py", "claim_pipeline.py",
    "chat_server.py", "chat.py", "organism.py", "planner.py", "reasoning_cli.py",
    "memory_cli.py", "subagent.py", "web.py", "infra.py", "proof.py",
    "theorems.py", "decompose.py",
]
EXPECTED_DOCS = ["ORGANISM.md", "AGENT_CAPABILITIES.md", "UX.md", "README.md"]

PLUGIN_TEMPLATE = '''export const manifest = {{
  name: "{name}",
  version: "0.1.0",
  description: "auto-scaffolded plugin {name}",
  permissions: ["organism", "lab-read"],
}};

export default function (pi, host) {{
  pi.registerTool({{
    name: "lab_{name}_ping",
    label: "{name} ping",
    description: "Auto-scaffolded placeholder for the {name} plugin",
    parameters: host.Type.Object({{}}),
    async execute() {{
      return host.textResult("{name} plugin ready", {{}});
    }},
  }});
}}
'''


def assess(root: str = DEFAULT_ROOT) -> dict[str, Any]:
    checks: dict[str, bool] = {}
    for p in EXPECTED_PLUGINS:
        checks[f"plugin:{p}"] = os.path.exists(os.path.join(PLUGINS_DIR, f"{p}.js"))
    for m in EXPECTED_MODULES:
        checks[f"module:{m}"] = os.path.exists(os.path.join(HERE, m))
    for d in EXPECTED_DOCS:
        checks[f"doc:{d}"] = os.path.exists(os.path.join(HERE, d))
    checks["asset:model_catalog"] = os.path.exists(
        os.path.join(HERE, "model_catalog.json"))
    try:
        sys.path.insert(0, HERE)
        from organism import Organism
        org = Organism(root)
        checks["organism:verified"] = org.verify()
        checks["organism:has_events"] = org.state()["seq"] > 0
    except Exception:
        checks["organism:verified"] = False
        checks["organism:has_events"] = False
    passed = sum(1 for v in checks.values() if v)
    return {"ts": time.time(), "score": round(passed / len(checks), 3),
            "passed": passed, "total": len(checks), "checks": checks,
            "gaps": sorted(k for k, v in checks.items() if not v)}


def propose(root: str = DEFAULT_ROOT) -> dict[str, Any]:
    from planner import Planner
    a = assess(root)
    pl = Planner(root)
    goals = []
    for gap in a["gaps"][:5]:
        goals.append(pl.create(f"Evolve infra: close {gap}", steps=[
            f"implement {gap}", "run selfcheck", "record receipt"],
            priority=2, budget=5, actor="infra-agent"))
    return {"assess": a, "proposed": goals}


def _selfcheck(root: str) -> dict[str, Any]:
    tmp = os.path.join(root, "_infra_selfcheck")
    try:
        proc = subprocess.run(
            [sys.executable, os.path.join(HERE, "lab.py"), "--root", tmp,
             "--selfcheck"], capture_output=True, text=True, timeout=180)
        out = proc.stdout.strip().splitlines()
        last = out[-1] if out else ""
        ok = "selfcheck:" in last and last.split()[1].split("/")[0] == last.split()[1].split("/")[1]
        return {"ok": ok, "summary": last, "returncode": proc.returncode}
    except Exception as e:
        return {"ok": False, "summary": f"error: {e}", "returncode": -1}


def evolve(root: str = DEFAULT_ROOT, dry_run: bool = False) -> dict[str, Any]:
    from organism import Organism
    org = Organism(root)
    before = assess(root)
    actions: list[dict[str, Any]] = []
    for gap in before["gaps"]:
        kind, _, name = gap.partition(":")
        act = {"gap": gap, "action": "none"}
        if kind == "plugin" and not dry_run:
            path = os.path.join(PLUGINS_DIR, f"{name}.js")
            if not os.path.exists(path):
                with open(path, "w") as f:
                    f.write(PLUGIN_TEMPLATE.format(name=name))
                act = {"gap": gap, "action": "scaffold_plugin", "path": path}
        elif kind == "doc" and not dry_run:
            path = os.path.join(HERE, name)
            if not os.path.exists(path):
                with open(path, "w") as f:
                    f.write(f"# {name}\n\n_Scaffolded by the infrastructure evolution agent._\n")
                act = {"gap": gap, "action": "scaffold_doc", "path": path}
        elif kind == "module" and not dry_run:
            act = {"gap": gap, "action": "escalate", "detail": "module gap requires human/agent implementation"}
        actions.append(act)
    sc = _selfcheck(root)
    after = assess(root)
    receipt = org.append("infra_evolve", "infra-agent", {
        "before_score": before["score"], "after_score": after["score"],
        "actions": [a["action"] for a in actions], "selfcheck": sc})
    return {"before": before, "after": after, "actions": actions,
            "selfcheck": sc, "receipt": receipt, "dry_run": dry_run}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--assess", action="store_true")
    ap.add_argument("--propose", action="store_true")
    ap.add_argument("--evolve", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    if args.assess:
        print(json.dumps(assess(args.root), indent=2))
    elif args.propose:
        print(json.dumps(propose(args.root), indent=2))
    elif args.evolve:
        print(json.dumps(evolve(args.root, args.dry_run), indent=2, default=str))
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
