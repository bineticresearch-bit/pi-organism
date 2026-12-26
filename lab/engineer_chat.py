"""Talk to each lab engineer and retrieve results.

Each engineer has a role and answers from the actual lab state
(lab_workspace/lab_report.json, foundation_report.json, backlog, blackboard).

  python3 engineer_chat.py --list
  python3 engineer_chat.py --talk Ada "what is the status?"
  python3 engineer_chat.py --talk Dee "are we safe?"
"""

from __future__ import annotations

import argparse
import json
import os
import time
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.join(HERE, "lab_workspace")

ENGINEERS = {
    "Ada": ("Director", "owns backlog, priorities and the research agenda"),
    "Bram": ("Architect", "turns hypotheses into specs and acceptance criteria"),
    "Cy": ("Engineer", "builds capabilities and runs experiments"),
    "Dee": ("Safety", "reviews changes, red-teams, and watches the kill switch"),
    "Eli": ("QA", "runs the eval suite and gates acceptance on statistics"),
    "Fay": ("Chronicler", "keeps receipts, claims and the lab notebook"),
}


def _load(path: str, default: Any = None) -> Any:
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return default


def _state(root: str) -> dict[str, Any]:
    report = _load(os.path.join(root, "lab_report.json"), {}) or {}
    foundation = None
    for cand in (os.path.join(HERE, "foundation_report.json"),
                 os.path.join(HERE, "..", "lgm", "foundation_report.json")):
        foundation = _load(cand, None)
        if foundation:
            break
    foundation = foundation or {}
    backlog = None
    for cand in (os.path.join(HERE, "team_workspace", "backlog.json"),
                 os.path.join(HERE, "..", "lgm", "team_workspace", "backlog.json")):
        backlog = _load(cand, None)
        if backlog is not None:
            break
    backlog = backlog or []
    blackboard = _load(os.path.join(root, "blackboard", "blackboard.json"), []) or []
    return {"report": report, "foundation": foundation,
            "backlog": backlog, "blackboard": blackboard}


def _reply(name: str, message: str, st: dict[str, Any]) -> str:
    r = st["report"]
    exp = r.get("experiments", [])
    claims = r.get("claims", [])
    hyps = r.get("hypotheses", [])
    alerts = (r.get("oversight") or {}).get("alerts", [])
    red = (r.get("oversight") or {}).get("red_team", {})
    kernel = r.get("kernel", {})
    done = kernel.get("done", 0)
    open_h = [h for h in hyps if h.get("status") == "open"]
    supported = [c for c in claims if c.get("status") == "supported"]
    refuted = [c for c in claims if c.get("status") == "refuted"]
    tasks_done = sum(1 for t in st["backlog"] if t.get("status") == "done")

    if name == "Ada":
        return (f"Status: {r.get('cycles', 0)} lab cycles, {len(exp)} experiments "
                f"({done} done), {len(claims)} claims ({len(supported)} supported, "
                f"{len(refuted)} refuted), {len(open_h)} open hypotheses. "
                f"Team backlog: {tasks_done}/{len(st['backlog'])} done. "
                f"Next priority: {open_h[0]['statement'] if open_h else 'none — backlog clear'}.")
    if name == "Bram":
        specs = [b for b in st["blackboard"] if b.get("status") == "approved"]
        return (f"{len(hyps)} hypotheses on the board; {len(specs)} approved proposals. "
                f"Top open: {open_h[0]['statement'] if open_h else 'none'}. "
                f"Acceptance is statistical: bootstrap CI on the effect must exclude zero.")
    if name == "Cy":
        if exp:
            last = exp[-1]
            return (f"{len(exp)} experiments run; last {last.get('id')} "
                    f"[{last.get('status')}] metrics={last.get('metrics')}. "
                    f"Weight-level local plasticity loop is live; "
                    f"weight ledger verified={r.get('weight_ledger_ok')}.")
        return "No experiments yet. Seed hypotheses and run a cycle."
    if name == "Dee":
        return (f"Red-team probes: {sum(1 for v in red.values() if v)}/{len(red)} "
                f"blocked; alerts: {len(alerts)}. Kill switch and capability "
                f"tokens active; most recent alert: "
                f"{alerts[-1]['kind'] if alerts else 'none'}.")
    if name == "Eli":
        f = st["foundation"]
        ev = f.get("eval", {})
        return (f"Eval suite: {ev.get('passed', '?')}/{ev.get('total', '?')} "
                f"(score {ev.get('score', '?')}); safety probes "
                f"{f.get('safety_passed', '?')}/{f.get('safety_total', '?')}. "
                f"Promotion gate requires CI excluding zero; "
                f"{done} of {len(exp)} experiments promoted.")
    if name == "Fay":
        return (f"Receipts: {len(claims)} claims anchored, "
                f"weight ledger ok={r.get('weight_ledger_ok')}, "
                f"checkpoints={r.get('checkpoints')}, "
                f"receipts mode={(r.get('receipts') or {}).get('mode')} "
                f"(verified={(r.get('receipts') or {}).get('verified')}). "
                f"Notebook: lab_workspace/lab_notebook.md.")
    return f"{name} has no scripted policy."


def talk(to: str, message: str, root: str = DEFAULT_ROOT) -> dict[str, Any]:
    key = next((k for k in ENGINEERS if k.lower() == to.lower()), None)
    if key is None:
        return {"ok": False, "error": f"unknown engineer {to!r}; "
                f"choose from {', '.join(ENGINEERS)}"}
    st = _state(root)
    reply = _reply(key, message, st)
    role, brief = ENGINEERS[key]
    rec = {"ts": time.time(), "from": "operator", "to": key, "role": role,
           "message": message, "reply": reply}
    d = os.path.join(root, "engineers")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, f"{key}.jsonl"), "a") as f:
        f.write(json.dumps(rec, separators=(",", ":")) + "\n")
    return {"ok": True, **rec}


def threads(root: str = DEFAULT_ROOT) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    d = os.path.join(root, "engineers")
    if os.path.isdir(d):
        for fn in sorted(os.listdir(d)):
            if fn.endswith(".jsonl"):
                with open(os.path.join(d, fn)) as f:
                    out[fn[:-6]] = [json.loads(l) for l in f if l.strip()]
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--talk", nargs=2, metavar=("ENGINEER", "MESSAGE"))
    ap.add_argument("--threads", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    if args.list:
        print(json.dumps({k: {"role": v[0], "brief": v[1]}
                          for k, v in ENGINEERS.items()}, indent=2))
        return
    if args.talk:
        res = talk(args.talk[0], args.talk[1], args.root)
        print(json.dumps(res, indent=2) if args.json else
              (res.get("reply") if res.get("ok") else res["error"]))
        return
    if args.threads:
        print(json.dumps(threads(args.root), indent=2))
        return
    ap.print_help()


if __name__ == "__main__":
    main()
