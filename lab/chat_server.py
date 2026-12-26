"""Shared organism chat server — many users, one mind.

HTTP + SSE, stdlib only:
  POST /join    {name}                  -> member
  GET  /history?since=seq               -> events
  GET  /stream?since=seq                -> SSE event stream
  POST /message {actor, text}           -> routes to organism mind / engineer / claim
  GET  /state                           -> organism snapshot

The chat is the main experience: every user talks into the same organism, sees
the same history, and can address engineers (@Ada), submit a claim (/claim ...)
or ask the organism (/status ...). Every message is an attributed, chained
event in organism/events.jsonl.

Run:  python3 chat_server.py --port 8787
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import engineer_chat                                   # noqa: E402
from claim_pipeline import ClaimPipeline               # noqa: E402
from llm import detect_backend                         # noqa: E402
from organism import Organism                          # noqa: E402

DEFAULT_ROOT = os.path.join(HERE, "lab_workspace")
DEFAULT_PORT = 8787


class OrganismChat:
    def __init__(self, root: str = DEFAULT_ROOT):
        self.root = root
        self.org = Organism(root)
        self.pipeline = ClaimPipeline(root)
        self.backend = detect_backend()

    # ---- the organism mind ----------------------------------------------
    def mind_reply(self, actor: str, text: str) -> str:
        st = self.org.state()
        if self.backend is not None:
            try:
                return self.backend.respond(
                    f"You are the shared lab organism. Users: {st['members']}, "
                    f"events: {st['seq']}. Reply to {actor}: {text}")
            except Exception:
                pass
        low = text.lower()
        if any(w in low for w in ("status", "what's up", "how are", "hello", "hi ")):
            return (f"organism online · seq {st['seq']} · {st['members']} member(s) · "
                    f"events {json.dumps(st['counts'])}")
        if "claim" in low and "submit" in low:
            return "use /claim <text> to submit, or /claim list to browse"
        return ("I'm the shared lab organism. Try: /status · /who · @Ada <question> · "
                "/claim <text> · /claim list")

    # ---- message routing -------------------------------------------------
    def handle_message(self, actor: str, text: str) -> list[dict[str, Any]]:
        text = (text or "").strip()
        if not text:
            return []
        out = [self.org.post(actor, text)]
        if text.startswith("/"):
            out += self._command(actor, text)
        elif text.startswith("@"):
            out += self._mention(actor, text)
        else:
            reply = self.mind_reply(actor, text)
            out.append(self.org.append("chat", "organism",
                                       {"text": reply, "reply_to": actor}))
        return out

    def _command(self, actor: str, text: str) -> list[dict[str, Any]]:
        parts = text.split(maxsplit=1)
        cmd = parts[0].lower()
        arg = parts[1].strip() if len(parts) > 1 else ""
        if cmd == "/who":
            ms = ", ".join(f"{m['name']}({m['role']})" for m in self.org.members())
            return [self.org.append("chat", "organism", {"text": f"members: {ms}"})]
        if cmd == "/status":
            return [self.org.append("chat", "organism",
                                    {"text": json.dumps(self.org.state())})]
        if cmd == "/help":
            return [self.org.append("chat", "organism", {
                "text": "/status · /who · @Ada <q> · /claim <text> · /claim list · /claim verify <id>"})]
        if cmd == "/claim":
            return self._claim(actor, arg)
        return [self.org.append("chat", "organism",
                                {"text": f"unknown command {cmd} (try /help)"})]

    def _claim(self, actor: str, arg: str) -> list[dict[str, Any]]:
        low = arg.lower()
        if low.startswith("list"):
            rows = [{"id": b["claim_id"], "verdict": b["verdict"],
                     "effect": b["public"]["effect"]} for b in self.pipeline.list()]
            return [self.org.append("chat", "organism",
                                    {"text": "claims: " + json.dumps(rows)})]
        if low.startswith("verify"):
            cid = arg.split()[-1]
            res = self.pipeline.verify(cid)
            return [self.org.append("chat", "organism",
                                    {"text": f"verify {cid}: {json.dumps(res)}"})]
        claim = arg or "local plasticity rule beats random init"
        b = self.pipeline.submit(claim, author=actor)
        ev = self.org.append("claim_result", actor, {
            "claim_id": b["claim_id"], "claim": claim, "verdict": b["verdict"],
            "effect": b["public"]["effect"],
            "replicated": b["replication"]["replicated"]})
        txt = (f"claim {b['claim_id']} -> {b['verdict']} · effect "
               f"{b['public']['effect']:+.3f} · replicated="
               f"{b['replication']['replicated']}")
        return [ev, self.org.append("chat", "organism", {"text": txt})]

    def _mention(self, actor: str, text: str) -> list[dict[str, Any]]:
        head, _, rest = text[1:].partition(" ")
        eng = head.strip().lower()
        valid = {k.lower(): k for k in engineer_chat.ENGINEERS}
        if eng not in valid:
            return [self.org.append("chat", "organism",
                                    {"text": f"unknown engineer @{head}; try @Ada @Dee @Eli"})]
        name = valid[eng]
        res = engineer_chat.talk(name, rest or "status?", root=self.root)
        reply = res.get("reply") if res.get("ok") else res.get("error", "error")
        return [self.org.append("engineer_reply", name,
                                {"to": actor, "question": rest, "reply": reply}),
                self.org.append("chat", name, {"text": reply, "reply_to": actor})]


# --------------------------------------------------------------------------
def make_handler(chat: OrganismChat):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            pass

        def _json(self, code: int, obj: Any) -> None:
            body = json.dumps(obj, default=str).encode()
            self.send_response(code)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(body)))
            self.send_header("access-control-allow-origin", "*")
            self.end_headers()
            self.wfile.write(body)

        def _body(self) -> dict[str, Any]:
            n = int(self.headers.get("content-length", 0) or 0)
            if not n:
                return {}
            try:
                return json.loads(self.rfile.read(n))
            except json.JSONDecodeError:
                return {}

        def do_GET(self) -> None:
            u = urlparse(self.path)
            q = parse_qs(u.query)
            since = int((q.get("since") or ["0"])[0])
            if u.path == "/state":
                return self._json(200, {"organism": chat.org.state(),
                                        "members": chat.org.members()})
            if u.path == "/history":
                return self._json(200, {"events": chat.org.history(since=since)})
            if u.path == "/stream":
                self.send_response(200)
                self.send_header("content-type", "text/event-stream")
                self.send_header("cache-control", "no-cache")
                self.send_header("connection", "keep-alive")
                self.send_header("access-control-allow-origin", "*")
                self.end_headers()
                last = since
                try:
                    while True:
                        for e in chat.org.history(since=last):
                            self.wfile.write(
                                f"data: {json.dumps(e, default=str)}\n\n".encode())
                            self.wfile.flush()
                            last = e["seq"] + 1
                        time.sleep(0.35)
                except (BrokenPipeError, ConnectionResetError):
                    return
            self._json(404, {"error": "not found"})

        def do_POST(self) -> None:
            u = urlparse(self.path)
            b = self._body()
            if u.path == "/join":
                m = chat.org.join(b.get("name", "anon"), b.get("role", "researcher"))
                return self._json(200, {"member": m})
            if u.path == "/message":
                evs = chat.handle_message(b.get("actor", "anon"),
                                          b.get("text", ""))
                return self._json(200, {"events": evs})
            self._json(404, {"error": "not found"})

    return Handler


def serve(root: str = DEFAULT_ROOT, port: int = DEFAULT_PORT) -> None:
    chat = OrganismChat(root)
    srv = ThreadingHTTPServer(("127.0.0.1", port), make_handler(chat))
    print(f"organism chat server: http://127.0.0.1:{port}  (root {root})")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = ap.parse_args()
    serve(args.root, args.port)


if __name__ == "__main__":
    main()
