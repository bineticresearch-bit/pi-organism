"""The Organism: one shared, append-only state for every user and session.

The lab is a single organism: users are temporary senses/hands (members),
sessions are ephemeral, but the organism's event log — chat, claims, engineer
replies, plugin actions — is global, ordered, hash-chained and replayable.

Concurrency: every append takes an exclusive flock on the log, so any number of
users / pi sessions / plugins can write safely. Every event carries `actor`,
`seq`, `prev` and `final` (hash), which is what makes multi-user growth
auditable rather than a merge conflict.

CLI:
  python3 organism.py --who
  python3 organism.py --post alice "hello organism"
  python3 organism.py --tail 20
  python3 organism.py --state
  python3 organism.py --verify
"""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import time
from contextlib import contextmanager
from typing import Any, Iterator

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.join(HERE, "lab_workspace")


class Organism:
    def __init__(self, root: str = DEFAULT_ROOT):
        self.dir = os.path.join(root, "organism")
        os.makedirs(self.dir, exist_ok=True)
        self.log_path = os.path.join(self.dir, "events.jsonl")
        self.members_path = os.path.join(self.dir, "members.json")
        self.lock_path = os.path.join(self.dir, ".lock")

    # ---- locking ---------------------------------------------------------
    @contextmanager
    def _locked(self) -> Iterator[None]:
        with open(self.lock_path, "a+") as lf:
            fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lf.fileno(), fcntl.LOCK_UN)

    # ---- low-level -------------------------------------------------------
    @staticmethod
    def _fp(text: str) -> str:
        return hashlib.sha256(text.encode()).hexdigest()[:16]

    def _read_all(self) -> list[dict[str, Any]]:
        if not os.path.exists(self.log_path):
            return []
        with open(self.log_path) as f:
            return [json.loads(l) for l in f if l.strip()]

    def _append_unlocked(self, kind: str, actor: str,
                         payload: dict[str, Any]) -> dict[str, Any]:
        events = self._read_all()
        seq = len(events)
        prev = events[-1]["final"] if events else ""
        rec = {"seq": seq, "kind": kind, "actor": actor,
               "ts": time.time(), "payload": payload, "prev": prev}
        body = json.dumps(rec, sort_keys=True, separators=(",", ":"))
        rec["final"] = self._fp(prev + body)
        with open(self.log_path, "a") as f:
            f.write(json.dumps(rec, separators=(",", ":")) + "\n")
        return rec

    def append(self, kind: str, actor: str,
               payload: dict[str, Any]) -> dict[str, Any]:
        with self._locked():
            return self._append_unlocked(kind, actor, payload)

    # ---- members ---------------------------------------------------------
    def _load_members(self) -> list[dict[str, Any]]:
        if not os.path.exists(self.members_path):
            return []
        try:
            with open(self.members_path) as f:
                return json.load(f)
        except json.JSONDecodeError:
            return []

    def join(self, name: str, role: str = "researcher") -> dict[str, Any]:
        name = (name or "anon").strip()[:40]
        with self._locked():
            members = self._load_members()
            existing = next((m for m in members if m["name"].lower() == name.lower()),
                            None)
            if existing:
                existing["last_seen"] = time.time()
                member = existing
            else:
                member = {"id": f"m-{len(members) + 1:04d}", "name": name,
                          "role": role, "joined_at": time.time(),
                          "last_seen": time.time()}
                members.append(member)
                self._append_unlocked("member_join", member["id"],
                                      {"name": name, "role": role})
            with open(self.members_path, "w") as f:
                json.dump(members, f, indent=2)
        return member

    def members(self) -> list[dict[str, Any]]:
        return self._load_members()

    # ---- chat ------------------------------------------------------------
    def post(self, actor: str, text: str, channel: str = "general") -> dict[str, Any]:
        return self.append("chat", actor, {"text": text, "channel": channel})

    def history(self, since: int = 0, limit: int = 200,
                kinds: list[str] | None = None) -> list[dict[str, Any]]:
        events = self._read_all()
        if kinds:
            events = [e for e in events if e["kind"] in kinds]
        return [e for e in events if e["seq"] >= since][:limit]

    def tail(self, n: int = 20) -> list[dict[str, Any]]:
        return self._read_all()[-n:]

    # ---- integrity / state ----------------------------------------------
    def verify(self) -> bool:
        tip = ""
        for rec in self._read_all():
            if rec.get("prev") != tip:
                return False
            body = {k: v for k, v in rec.items() if k != "final"}
            body_s = json.dumps(body, sort_keys=True, separators=(",", ":"))
            if self._fp(tip + body_s) != rec["final"]:
                return False
            tip = rec["final"]
        return True

    def state(self) -> dict[str, Any]:
        events = self._read_all()
        counts: dict[str, int] = {}
        for e in events:
            counts[e["kind"]] = counts.get(e["kind"], 0) + 1
        return {"seq": len(events), "tip": events[-1]["final"] if events else "",
                "members": len(self._load_members()),
                "counts": counts, "verified": self.verify()}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--who", action="store_true")
    ap.add_argument("--join")
    ap.add_argument("--post", nargs=2, metavar=("ACTOR", "TEXT"))
    ap.add_argument("--emit", nargs=3, metavar=("KIND", "ACTOR", "TEXT"))
    ap.add_argument("--tail", type=int)
    ap.add_argument("--state", action="store_true")
    ap.add_argument("--verify", action="store_true")
    args = ap.parse_args()
    org = Organism(args.root)

    if args.join:
        print(json.dumps(org.join(args.join), indent=2)); return
    if args.post:
        ev = org.post(args.post[0], args.post[1])
        print(json.dumps(ev, indent=2)); return
    if args.emit:
        ev = org.append(args.emit[0], args.emit[1], {"text": args.emit[2]})
        print(json.dumps(ev, indent=2)); return
    if args.who or args.state:
        print(json.dumps({"members": org.members(), "state": org.state()},
                         indent=2, default=str)); return
    if args.tail is not None:
        for e in org.tail(args.tail):
            print(f"[{e['seq']:04d}] {e['kind']:12s} {e['actor']:10s} "
                  f"{json.dumps(e['payload'])[:120]}")
        return
    if args.verify:
        print("verified" if org.verify() else "BROKEN"); return
    ap.print_help()


if __name__ == "__main__":
    main()
