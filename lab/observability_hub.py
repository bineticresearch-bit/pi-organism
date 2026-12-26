"""Observability hub for the autonomous lab + pi fork.

  python3 observability_hub.py --snapshot
  python3 observability_hub.py --json
  python3 observability_hub.py --serve --port 8765     # dashboard at /

Reads lab_workspace/*, team_workspace/*, foundation_report.json and the pi
event stream (observability/pi_events.jsonl).
"""

from __future__ import annotations

import argparse
import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.join(HERE, "lab_workspace")
OBS_DIR = os.path.join(HERE, "observability")
PI_EVENTS = os.path.join(OBS_DIR, "pi_events.jsonl")


def _load(path: str, default: Any = None) -> Any:
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return default


def _tail_jsonl(path: str, n: int = 20) -> list[dict[str, Any]]:
    if not os.path.exists(path):
        return []
    with open(path) as f:
        lines = [l for l in f if l.strip()]
    return [json.loads(l) for l in lines[-n:]]


def record_event(kind: str, payload: dict[str, Any]) -> dict[str, Any]:
    os.makedirs(OBS_DIR, exist_ok=True)
    rec = {"ts": time.time(), "kind": kind, "payload": payload}
    with open(PI_EVENTS, "a") as f:
        f.write(json.dumps(rec, default=str, separators=(",", ":")) + "\n")
    return rec


def snapshot(root: str = DEFAULT_ROOT) -> dict[str, Any]:
    report = _load(os.path.join(root, "lab_report.json"), {}) or {}
    foundation = (_load(os.path.join(HERE, "foundation_report.json"), None)
                  or _load(os.path.join(HERE, "..", "lgm", "foundation_report.json"), {}) or {})
    team = (_load(os.path.join(HERE, "team_workspace", "team_report.json"), None)
            or _load(os.path.join(HERE, "..", "lgm", "team_workspace", "team_report.json"), {}) or {})
    threads = {}
    edir = os.path.join(root, "engineers")
    if os.path.isdir(edir):
        for fn in sorted(os.listdir(edir)):
            if fn.endswith(".jsonl"):
                msgs = _tail_jsonl(os.path.join(edir, fn), 3)
                threads[fn[:-6]] = {"messages": len(_tail_jsonl(os.path.join(edir, fn), 999)),
                                    "last": msgs[-1] if msgs else None}
    return {
        "ts": time.time(),
        "lab": {
            "cycles": report.get("cycles", 0),
            "backend": report.get("backend", "none"),
            "experiments": len(report.get("experiments", [])),
            "claims": len(report.get("claims", [])),
            "hypotheses": len(report.get("hypotheses", [])),
            "weight_ledger_ok": report.get("weight_ledger_ok"),
            "receipts": report.get("receipts", {}),
            "alerts": (report.get("oversight") or {}).get("alerts", []),
            "red_team": (report.get("oversight") or {}).get("red_team", {}),
            "history": report.get("history", []),
        },
        "foundation": {
            "eval": foundation.get("eval", {}),
            "safety_passed": foundation.get("safety_passed"),
            "safety_total": foundation.get("safety_total"),
            "all_passed": foundation.get("all_passed"),
        },
        "team": {
            "tasks_done": team.get("tasks_done"),
            "tasks_total": team.get("tasks_total"),
            "hyper_time_factor": team.get("hyper_time_factor"),
        },
        "engineers": threads,
        "pi_events": _tail_jsonl(PI_EVENTS, 20),
    }


DASHBOARD = """<!doctype html><html><head><meta charset="utf-8">
<title>Autonomous Lab — Observability</title>
<style>
body{font-family:system-ui,sans-serif;margin:2rem;background:#0f1115;color:#e6e6e6}
pre{background:#171a21;padding:1rem;border-radius:8px;overflow:auto}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:1rem}
.card{background:#171a21;padding:1rem;border-radius:8px}
h1,h2{color:#8ab4f8}.k{color:#9aa0a6;font-size:.8rem;text-transform:uppercase}
.v{font-size:1.6rem}
</style></head><body>
<h1>Autonomous Lab — Observability</h1>
<div id="cards" class="grid"></div>
<h2>Snapshot</h2><pre id="snap">loading…</pre>
<p><a href="/api/snapshot" style="color:#8ab4f8">/api/snapshot</a></p>
<script>
async function tick(){
  const s = await (await fetch('/api/snapshot')).json();
  const cards = [
    ['cycles', s.lab.cycles], ['experiments', s.lab.experiments],
    ['claims', s.lab.claims], ['hypotheses', s.lab.hypotheses],
    ['weight ledger', String(s.lab.weight_ledger_ok)],
    ['receipts', (s.lab.receipts||{}).mode||'-'],
    ['eval', (s.foundation.eval||{}).score ?? '-'],
    ['red team', Object.values(s.lab.red_team||{}).filter(Boolean).length + '/' + Object.keys(s.lab.red_team||{}).length],
    ['team tasks', (s.team.tasks_done??'-') + '/' + (s.team.tasks_total??'-')],
    ['hyper-time x', s.team.hyper_time_factor ?? '-']
  ];
  document.getElementById('cards').innerHTML = cards.map(([k,v]) =>
    `<div class="card"><div class="k">${k}</div><div class="v">${v}</div></div>`).join('');
  document.getElementById('snap').textContent = JSON.stringify(s, null, 2);
}
tick(); setInterval(tick, 3000);
</script></body></html>"""


class _Handler(BaseHTTPRequestHandler):
    root = DEFAULT_ROOT

    def log_message(self, fmt: str, *args: Any) -> None:
        pass

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("content-type", ctype)
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path in ("/", "/index.html"):
            self._send(200, DASHBOARD.encode(), "text/html; charset=utf-8")
        elif self.path.startswith("/api/snapshot"):
            self._send(200, json.dumps(snapshot(self.root), default=str).encode(),
                       "application/json")
        else:
            self._send(404, b"not found", "text/plain")


def serve(port: int = 8765, root: str = DEFAULT_ROOT) -> None:
    handler = type("H", (_Handler,), {"root": root})
    srv = ThreadingHTTPServer(("127.0.0.1", port), handler)
    print(f"observability dashboard: http://127.0.0.1:{port}/")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--snapshot", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--serve", action="store_true")
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()
    if args.serve:
        serve(args.port, args.root)
        return
    snap = snapshot(args.root)
    if args.json or args.snapshot:
        print(json.dumps(snap, indent=2, default=str))
        return
    ap.print_help()


if __name__ == "__main__":
    main()
