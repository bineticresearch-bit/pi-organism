"""Organism chat client — the main experience, in the terminal.

Multiple users run this against one chat_server; everyone joins the same
organism, sees the same stream, and every message is an attributed event.

  python3 chat_server.py --port 8787          # one shared organism
  python3 chat.py --name alice                # user 1
  python3 chat.py --name bob                  # user 2 (same room)

  python3 chat.py --name alice --once "/status"
  python3 chat.py --name alice --once "/claim local rule beats random init"
  python3 chat.py --name alice --once "@Ada what is the status?"
  python3 chat.py --local --once "/status"    # in-process, no server

Inside chat: /status /who /help /claim <text> /claim list /claim verify <id>
             @Ada|@Bram|@Cy|@Dee|@Eli|@Fay <question>
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
import urllib.parse
import urllib.request
from typing import Any

HERE = __file__.rsplit("/", 1)[0]
if HERE not in sys.path:
    sys.path.insert(0, HERE)

DEFAULT_SERVER = "http://127.0.0.1:8787"
DEFAULT_ROOT = HERE + "/lab_workspace"

C = {
    "reset": "\033[0m", "bold": "\033[1m", "dim": "\033[2m",
    "cyan": "\033[96m", "green": "\033[92m", "red": "\033[91m",
    "yellow": "\033[93m", "magenta": "\033[95m", "blue": "\033[94m",
    "white": "\033[97m", "grey": "\033[90m",
}


def color(s: str, c: str, on: bool = True) -> str:
    return f"{C[c]}{s}{C['reset']}" if on else s


def _post(server: str, path: str, obj: dict[str, Any],
          timeout: float = 60.0) -> dict[str, Any]:
    body = json.dumps(obj).encode()
    req = urllib.request.Request(f"{server}{path}", data=body, method="POST",
                                 headers={"content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def _get(server: str, path: str, timeout: float = 15.0) -> dict[str, Any]:
    with urllib.request.urlopen(f"{server}{path}", timeout=timeout) as r:
        return json.loads(r.read())


def format_event(e: dict[str, Any], on: bool = True) -> str:
    actor = e.get("actor", "?")
    # only chat lines are rendered; structured events (claim_result,
    # engineer_reply, member_join) stay in the organism log for audit/observability
    if e.get("kind", "chat") != "chat":
        return ""
    p = e.get("payload", {})
    text = p.get("text", "")
    if actor == "organism":
        name = color("organism", "green", on)
    elif actor in ("Ada", "Bram", "Cy", "Dee", "Eli", "Fay"):
        name = color(actor, "magenta", on)
    else:
        name = color(actor, "cyan", on)
    ts = time.strftime("%H:%M:%S", time.localtime(e.get("ts", time.time())))
    return f"{color('['+ts+']', 'grey', on)} {name}{color(':', 'grey', on)} {text}"


def post_message(server: str, actor: str, text: str) -> list[dict[str, Any]]:
    return _post(server, "/message", {"actor": actor, "text": text})["events"]


def run_once(name: str, text: str, server: str, on: bool = True) -> None:
    _post(server, "/join", {"name": name})
    for e in post_message(server, name, text):
        line = format_event(e, on)
        if line:
            print(line)


def run_local_once(name: str, text: str, root: str, on: bool = True) -> None:
    from chat_server import OrganismChat
    chat = OrganismChat(root)
    chat.org.join(name)
    for e in chat.handle_message(name, text):
        line = format_event(e, on)
        if line:
            print(line)


def stream(server: str, on: bool = True, stop: threading.Event | None = None) -> None:
    last = _get(server, "/history?since=0")["events"]
    for e in last:
        line = format_event(e, on)
        if line:
            print(line)
    since = (last[-1]["seq"] + 1) if last else 0
    while not (stop and stop.is_set()):
        try:
            with urllib.request.urlopen(
                    f"{server}/stream?since={since}", timeout=300) as r:
                for raw in r:
                    if stop and stop.is_set():
                        return
                    line = raw.decode("utf-8", "replace").strip()
                    if not line.startswith("data: "):
                        continue
                    e = json.loads(line[6:])
                    since = e["seq"] + 1
                    out = format_event(e, on)
                    if out:
                        print(out, flush=True)
        except Exception:
            if stop and stop.is_set():
                return
            time.sleep(1.0)


def run_interactive(name: str, server: str, on: bool = True) -> None:
    m = _post(server, "/join", {"name": name})["member"]
    print(color(f"◆ LGM ORGANISM", "cyan", on),
          color(f"· joined as {m['name']} ({m['id']})", "grey", on))
    print(color("  /help · /status · /who · @Ada <q> · /claim <text> · Ctrl-C to leave",
                "grey", on))
    stop = threading.Event()
    t = threading.Thread(target=stream, args=(server, on, stop), daemon=True)
    t.start()
    try:
        while True:
            text = input()
            if not text.strip():
                continue
            _ = post_message(server, name, text)
            if text.strip() in ("/quit", "/exit"):
                break
    except (KeyboardInterrupt, EOFError):
        pass
    finally:
        stop.set()
        print(color("\nleft the organism (state persists)", "grey", on))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="guest")
    ap.add_argument("--server", default=DEFAULT_SERVER)
    ap.add_argument("--local", action="store_true")
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--once")
    ap.add_argument("--no-color", action="store_true")
    args = ap.parse_args()
    on = not args.no_color

    if args.once is not None:
        if args.local:
            run_local_once(args.name, args.once, args.root, on)
        else:
            run_once(args.name, args.once, args.server, on)
        return
    if args.local:
        from chat_server import OrganismChat
        chat = OrganismChat(args.root)
        chat.org.join(args.name)
        print(color("◆ LGM ORGANISM (local)", "cyan", on))
        try:
            while True:
                text = input()
                if not text.strip():
                    continue
                for e in chat.handle_message(args.name, text):
                    line = format_event(e, on)
                    if line:
                        print(line)
                if text.strip() in ("/quit", "/exit"):
                    break
        except (KeyboardInterrupt, EOFError):
            pass
        return
    run_interactive(args.name, args.server, on)


if __name__ == "__main__":
    main()
