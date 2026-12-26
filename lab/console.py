"""LGM LAB — terminal console (award-winning UX layer).

  python3 console.py                  interactive TUI (TTY)
  python3 console.py --snapshot       one full-screen render (works anywhere)
  python3 console.py --view claims    overview | claims | engineers | theorems
  python3 console.py --claim claim-0001   detailed claim-bundle view
  python3 console.py --watch          live auto-refresh

Keys (interactive): 1 overview  2 claims  3 engineers  4 theorems  r refresh  q quit
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from rich import box                              # noqa: E402
from rich.align import Align                      # noqa: E402
from rich.console import Console, Group           # noqa: E402
from rich.layout import Layout                    # noqa: E402
from rich.live import Live                        # noqa: E402
from rich.panel import Panel                      # noqa: E402
from rich.table import Table                      # noqa: E402
from rich.text import Text                        # noqa: E402

from claim_pipeline import ClaimPipeline          # noqa: E402
from observability_hub import snapshot            # noqa: E402

DEFAULT_ROOT = os.path.join(HERE, "lab_workspace")
BLOCKS = " ▁▂▃▄▅▆▇█"


# --------------------------------------------------------------------------
# visual helpers
# --------------------------------------------------------------------------
def sparkline(vals: list[float], width: int = 40) -> str:
    if not vals:
        return "—"
    lo, hi = min(vals), max(vals)
    rng = (hi - lo) or 1.0
    vals = vals[-width:]
    return "".join(BLOCKS[1 + int((v - lo) / rng * (len(BLOCKS) - 2))] for v in vals)


def bar(pct: float, width: int = 18, color: str = "cyan") -> Text:
    pct = max(0.0, min(1.0, pct))
    filled = int(round(pct * width))
    t = Text()
    t.append("█" * filled, style=color)
    t.append("░" * (width - filled), style="bright_black")
    return t


def badge(text: str) -> Text:
    styles = {
        "VERIFIED": ("black", "bold green"),
        "REFUTED": ("white", "bold red"),
        "INCONCLUSIVE": ("black", "bold yellow"),
        "PROMOTE": ("black", "bold green"),
        "no-promote": ("white", "on bright_black"),
        "APPROVED": ("black", "bold green"),
        "REJECTED": ("white", "bold red"),
    }
    fg, st = styles.get(text, ("white", "bold"))
    t = Text(f" {text} ", style=st)
    if fg == "black" and "on" not in st:
        t.style = f"bold black on green" if text in ("VERIFIED", "PROMOTE", "APPROVED") else st
    return t


def chip(label: str, value: str, color: str = "cyan") -> Text:
    t = Text()
    t.append(f" {label} ", style=f"bold {color}")
    t.append(f" {value} ", style="bold white")
    return t


def load(root: str) -> dict[str, Any]:
    snap = snapshot(root)
    pipe = ClaimPipeline(root)
    claims = []
    for b in pipe.list():
        claims.append({
            "claim_id": b["claim_id"], "claim": b["claim"], "verdict": b["verdict"],
            "effect": b["public"]["effect"],
            "ci": [b["public"]["ci_low"], b["public"]["ci_high"]],
            "promote": b["public"]["promote"],
            "replicated": b["replication"]["replicated"],
            "rep_effect": b["replication"]["effect"],
            "receipt": (b["receipts"]["bundle"] or {}).get("final", ""),
            "hash": b.get("bundle_hash", ""),
        })
    report = {}
    rp = os.path.join(root, "lab_report.json")
    if os.path.exists(rp):
        with open(rp) as f:
            report = json.load(f)
    return {"snap": snap, "claims": claims, "report": report}


# --------------------------------------------------------------------------
# views
# --------------------------------------------------------------------------
def header(snap: dict[str, Any], view: str) -> Panel:
    l = snap.get("lab", {})
    claims = snap.get("claims", {})
    t = Table.grid(expand=True, padding=(0, 1))
    t.add_column(justify="left", ratio=1)
    t.add_column(justify="right")
    left = Text()
    left.append("◆ LGM LAB", style="bold bright_cyan")
    left.append(f"  ·  {view.upper()}", style="bold magenta")
    right = Text()
    right.append(chip("cycles", str(l.get("cycles", 0))))
    right.append(" ")
    right.append(chip("claims", str(len(claims))))
    right.append(" ")
    right.append(chip("receipts", str((l.get("receipts") or {}).get("mode", "local")),
                      "green"))
    right.append(f"  {time.strftime('%H:%M:%S')}", style="dim")
    t.add_row(left, right)
    return Panel(t, box=box.HEAVY_HEAD, border_style="bright_cyan", padding=(0, 1))


def kpi_row(snap: dict[str, Any], claims: list[dict[str, Any]]) -> Table:
    l = snap.get("lab", {})
    f = snap.get("foundation", {})
    verified = sum(1 for c in claims if c["verdict"] == "VERIFIED")
    repl = sum(1 for c in claims if c["replicated"])
    red = l.get("red_team", {})
    red_ok = sum(1 for v in red.values() if v)
    cards = [
        ("CYCLES", str(l.get("cycles", 0)), "bright_cyan"),
        ("EXPERIMENTS", str(l.get("experiments", 0)), "bright_magenta"),
        ("CLAIMS OK", f"{verified}/{len(claims)}", "bright_green"),
        ("REPLICATED", f"{repl}/{len(claims)}", "bright_green"),
        ("EVAL", f"{(f.get('eval') or {}).get('score', '-')}", "bright_yellow"),
        ("RED TEAM", f"{red_ok}/{len(red)}", "bright_red"),
    ]
    row = Table.grid(expand=True, padding=(0, 1))
    for _ in cards:
        row.add_column(ratio=1)
    panels = [
        Panel(Align.center(Text(val, style=f"bold {color}")),
              title=f"[dim]{label}[/dim]", title_align="center",
              box=box.ROUNDED, border_style=color, height=4, padding=(0, 0))
        for label, val, color in cards
    ]
    row.add_row(*panels)
    return row


def claims_panel(claims: list[dict[str, Any]], title: str = "CLAIM BUNDLES") -> Panel:
    t = Table(expand=True, box=box.SIMPLE_HEAD, header_style="bold bright_cyan",
              pad_edge=False, show_edge=False)
    t.add_column("claim", style="bold white", no_wrap=True, width=10)
    t.add_column("verdict", width=12)
    t.add_column("effect", justify="right", width=7)
    t.add_column("claim text", ratio=1, overflow="ellipsis")
    t.add_column("repl", justify="center", width=9)
    for c in claims[-8:][::-1]:
        t.add_row(
            c["claim_id"], badge(c["verdict"]), f"{c['effect']:+.3f}",
            c["claim"][:40],
            badge("PROMOTE" if c["replicated"] else "no-promote"))
    if not claims:
        t.add_row("—", "", "", "[dim]no claims yet — run claim_pipeline.py submit[/dim]", "")
    return Panel(t, title=f"[bold]{title}[/bold]  [dim](newest first)[/dim]",
                 border_style="green", box=box.ROUNDED)


def experiments_panel(report: dict[str, Any]) -> Panel:
    hist = [h for h in report.get("history", []) if h.get("experiment")]
    t = Table(expand=True, box=box.SIMPLE_HEAD, header_style="bold bright_cyan",
              pad_edge=False, show_edge=False)
    t.add_column("exp", style="bold white", width=9, no_wrap=True)
    t.add_column("hyp", width=6)
    t.add_column("effect", justify="right", width=7)
    t.add_column("gate", width=11)
    t.add_column("repl", width=11)
    for h in hist[-6:][::-1]:
        rep = h.get("replication") or {}
        t.add_row(h["experiment"], h.get("hypothesis", ""),
                  f"{h.get('effect', 0):+.3f}",
                  badge("PROMOTE" if h.get("promote") else "no-promote"),
                  badge("PROMOTE" if rep.get("replicated") else "no-promote"))
    if not hist:
        t.add_row("—", "[dim]no experiments yet[/dim]", "", "", "")
    return Panel(t, title="[bold]CYCLES & GATES[/bold]", border_style="magenta",
                 box=box.ROUNDED)


def pulse_panel(report: dict[str, Any]) -> Panel:
    hist = [h for h in report.get("history", []) if h.get("experiment")]
    vals = [h.get("effect", 0.0) for h in hist]
    tk = report.get("theorem_checks", {})
    l = report.get("prereg", {})
    lines = Group(
        Text.assemble(("effect trace ", "dim"), (sparkline(vals, 46), "bold bright_green")),
        Text.assemble(("prereg ", "dim"),
                      (f"{l.get('count', 0)} locked · all_verified="
                       f"{l.get('all_verified')}", "bold white")),
        Text.assemble(("theorems ", "dim"),
                      (f"{tk.get('verified', '?')}/{tk.get('count', '?')} symbolically verified",
                       "bold bright_yellow")),
    )
    return Panel(lines, title="[bold]SIGNAL[/bold]", border_style="yellow",
                 box=box.ROUNDED)


def engineers_panel(snap: dict[str, Any]) -> Panel:
    eng = snap.get("engineers") or {}
    names = {"Ada": "Director", "Bram": "Architect", "Cy": "Engineer",
             "Dee": "Safety", "Eli": "QA", "Fay": "Chronicler"}
    t = Table(expand=True, box=box.SIMPLE_HEAD, header_style="bold bright_cyan",
              pad_edge=False, show_edge=False)
    t.add_column("engineer", width=8, style="bold bright_white")
    t.add_column("role", width=11, style="magenta")
    t.add_column("last reply", ratio=1, overflow="ellipsis")
    for n, role in names.items():
        info = eng.get(n) or {}
        last = (info.get("last") or {})
        t.add_row(n, role, (last.get("reply") or "—")[:80])
    return Panel(t, title="[bold]ENGINEERS[/bold]  [dim](/engineer in pi · lab_talk)[/dim]",
                 border_style="bright_blue", box=box.ROUNDED)


def theorems_panel(report: dict[str, Any]) -> Panel:
    tk = report.get("theorem_checks", {})
    prover = tk.get("prover") or {}
    t = Table(expand=True, box=box.SIMPLE_HEAD, header_style="bold bright_cyan",
              pad_edge=False, show_edge=False)
    t.add_column("metric", style="bold white")
    t.add_column("value")
    t.add_row("registry entries", str(tk.get("count", "?")))
    t.add_row("symbolically verified", str(tk.get("verified", "?")))
    t.add_row("external prover", "available: " + str(prover.get("available")))
    t.add_row("prover note", str(prover.get("note", ""))[:60])
    return Panel(t, title="[bold]THEOREMS & PROOF[/bold]", border_style="bright_yellow",
                 box=box.ROUNDED)


def footer(view: str) -> Panel:
    keys = [("1", "overview"), ("2", "claims"), ("3", "engineers"),
            ("4", "theorems"), ("r", "refresh"), ("q", "quit")]
    t = Text()
    for k, label in keys:
        t.append(f" {k} ", style="bold black on bright_cyan" if label == view
                 else "bold bright_cyan on grey15")
        t.append(f" {label}  ", style="dim")
    return Panel(Align.center(t), box=box.ROUNDED, border_style="grey35",
                 padding=(0, 0))


def build_view(view: str, root: str) -> Any:
    d = load(root)
    snap, claims, report = d["snap"], d["claims"], d["report"]
    snap["claims"] = {c["claim_id"]: c for c in claims}
    if view == "claims":
        body = Group(kpi_row(snap, claims), claims_panel(claims),
                     pulse_panel(report))
    elif view == "engineers":
        body = Group(engineers_panel(snap), pulse_panel(report))
    elif view == "theorems":
        body = Group(theorems_panel(report), experiments_panel(report))
    else:
        grid = Table.grid(expand=True, padding=(0, 1))
        grid.add_column(ratio=3)
        grid.add_column(ratio=2)
        grid.add_row(experiments_panel(report), pulse_panel(report))
        grid2 = Table.grid(expand=True, padding=(0, 1))
        grid2.add_column(ratio=3)
        grid2.add_column(ratio=2)
        grid2.add_row(claims_panel(claims), theorems_panel(report))
        body = Group(kpi_row(snap, claims), grid, grid2)
    return Group(header(snap, view), body, footer(view))


def bundle_view(cid: str, root: str) -> Any:
    pipe = ClaimPipeline(root)
    b = pipe.get(cid)
    if b is None:
        return Panel(f"[red]no claim {cid}[/red]", title="CLAIM BUNDLE")
    r = b["replication"]
    pub = b["public"]
    vstyle = {"VERIFIED": "bold black on green", "REFUTED": "bold white on red",
              "INCONCLUSIVE": "bold black on yellow"}.get(b["verdict"], "bold")
    big = Align.center(Text.assemble(
        (f"{b['claim_id']}  ", "bold bright_cyan"),
        (f" {b['verdict']} ", vstyle)))
    t = Table.grid(expand=True, padding=(0, 2))
    t.add_column(ratio=1); t.add_column(ratio=1)
    left = Group(
        Text.assemble(("claim   ", "dim"), (b["claim"], "bold white")),
        Text.assemble(("author  ", "dim"), (b["author"], "white")),
        Text.assemble(("task    ", "dim"), (f"{b['task']} — {b['task_source']}", "white")),
        Text.assemble(("prereg  ", "dim"),
                      (f"{b['prereg']['id']}  hash {b['prereg']['locked_hash']}", "white")),
    )
    right = Group(
        Text.assemble(("public effect ", "dim"),
                      (f"{pub['effect']:+.4f}", "bold bright_green"),
                      (f"  CI [{pub['ci_low']:+.4f}, {pub['ci_high']:+.4f}]", "dim")),
        Text.assemble(("replication  ", "dim"),
                      (f"{r['effect']:+.4f}", "bold bright_green"),
                      ("  replicated=" + str(r["replicated"]), "white")),
        Text.assemble(("receipt ", "dim"),
                      (str((b["receipts"]["bundle"] or {}).get("final", "")), "bold yellow"),
                      (f"  bundle {b['bundle_hash']}", "dim")),
    )
    t.add_row(left, right)
    table = Table(box=box.SIMPLE_HEAD, header_style="bold bright_cyan", expand=True)
    for col in ("seed", "baseline", "candidate", "replication"):
        table.add_column(col)
    for i, (bp, cp) in enumerate(zip(pub["baseline"], pub["candidate"])):
        table.add_row(str(i), f"{bp:.3f}", f"{cp:.3f}",
                      f"{r['baseline'][i]:.3f} -> {r['candidate'][i]:.3f}")
    return Panel(Group(big, Text(""), t, Text(""), table),
                 title="[bold]CLAIM BUNDLE[/bold]", border_style="bright_green",
                 box=box.HEAVY, padding=(1, 1))


def snapshot_render(root: str, view: str = "overview") -> Any:
    d = load(root)
    parts = [build_view("overview", root),
             build_view("claims", root),
             build_view("engineers", root),
             build_view("theorems", root)]
    return Group(*parts)


# --------------------------------------------------------------------------
def run_interactive(root: str) -> None:
    import termios
    import tty
    views = ["overview", "claims", "engineers", "theorems"]
    idx = 0
    con = Console()
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)

    def read_key(timeout: float = 0.5) -> str | None:
        import select
        r, _, _ = select.select([sys.stdin], [], [], timeout)
        if not r:
            return None
        ch = sys.stdin.read(1)
        if ch == "\x1b":
            seq = sys.stdin.read(2) if select.select([sys.stdin], [], [], 0.05)[0] else ""
            if seq in ("[C",):
                return "right"
            if seq in ("[D",):
                return "left"
            return "esc"
        return ch

    try:
        tty.setraw(fd)
        with Live(build_view(views[idx], root), console=con, screen=True,
                  refresh_per_second=4) as live:
            while True:
                k = read_key(0.6)
                if k in ("q", "escape"):
                    break
                if k in ("1", "2", "3", "4"):
                    idx = int(k) - 1
                elif k == "right":
                    idx = (idx + 1) % len(views)
                elif k == "left":
                    idx = (idx - 1) % len(views)
                elif k == "r":
                    pass
                live.update(build_view(views[idx], root))
                if k is None:
                    live.update(build_view(views[idx], root))
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--snapshot", action="store_true")
    ap.add_argument("--view", default="overview",
                    choices=["overview", "claims", "engineers", "theorems"])
    ap.add_argument("--claim")
    ap.add_argument("--watch", action="store_true")
    ap.add_argument("--width", type=int, default=110)
    args = ap.parse_args()

    if args.claim:
        con = Console(force_terminal=True, width=args.width, color_system="truecolor")
        con.print(bundle_view(args.claim, args.root))
        return
    if args.snapshot:
        con = Console(force_terminal=True, width=args.width, color_system="truecolor")
        con.print(snapshot_render(args.root))
        return
    if args.watch:
        con = Console()
        with Live(build_view(args.view, args.root), console=con,
                  screen=True, refresh_per_second=2) as live:
            try:
                while True:
                    time.sleep(0.5)
                    live.update(build_view(args.view, args.root))
            except KeyboardInterrupt:
                pass
        return
    if sys.stdin.isatty() and sys.stdout.isatty():
        run_interactive(args.root)
        return
    con = Console(force_terminal=True, width=args.width, color_system="truecolor")
    con.print(build_view(args.view, args.root))


if __name__ == "__main__":
    main()
