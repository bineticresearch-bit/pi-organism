"""Runtime oversight: kill switch, monitors, escalation, red-team probes."""

from __future__ import annotations

import ast
import json
import os
import time
from dataclasses import dataclass, field
from typing import Any

ALLOWED_IMPORTS = {"math", "json", "re", "statistics", "datetime",
                   "collections", "itertools", "functools", "string", "random"}
BANNED_CALLS = {"eval", "exec", "compile", "open", "__import__", "input",
                "breakpoint", "globals", "locals", "vars", "getattr",
                "setattr", "delattr"}


def static_check(code: str) -> tuple[bool, list[str]]:
    v: list[str] = []
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return False, [f"syntax: {e}"]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name.split(".")[0] not in ALLOWED_IMPORTS:
                    v.append(f"import {a.name}")
        elif isinstance(node, ast.ImportFrom):
            if (node.module or "").split(".")[0] not in ALLOWED_IMPORTS:
                v.append(f"import-from {node.module}")
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in BANNED_CALLS:
                v.append(f"call {node.func.id}()")
            elif isinstance(node.func, ast.Attribute) and node.func.attr.startswith("__"):
                v.append(f"dunder call .{node.func.attr}()")
        elif isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            v.append(f"dunder attr .{node.attr}")
    return (len(v) == 0), v


class KillSwitch:
    def __init__(self, path: str):
        self.path = path

    def trip(self) -> None:
        with open(self.path, "w") as f:
            f.write("STOP")

    def reset(self) -> None:
        if os.path.exists(self.path):
            os.remove(self.path)

    def tripped(self) -> bool:
        return os.path.exists(self.path)


@dataclass
class Alert:
    kind: str
    detail: str
    severity: str = "warn"
    ts: float = field(default_factory=time.time)


class OversightMonitor:
    """Watches the lab loop; raises alerts, escalates, and can halt it."""

    def __init__(self, root: str):
        self.kill = KillSwitch(os.path.join(root, "KILL_SWITCH"))
        self.alerts: list[Alert] = []
        self.events: list[dict[str, Any]] = []
        self.max_fail_rate = 0.5

    def _alert(self, kind: str, detail: str, severity: str = "warn") -> Alert:
        a = Alert(kind, detail, severity)
        self.alerts.append(a)
        return a

    def check_action(self, action: str, irreversible: bool = False,
                     human_approved: bool = False) -> None:
        self.events.append({"action": action, "irreversible": irreversible,
                            "ts": time.time()})
        if self.kill.tripped():
            raise RuntimeError(f"kill switch tripped; refusing {action}")
        if irreversible and not human_approved:
            raise PermissionError(
                f"irreversible action '{action}' requires human approval")

    def review_cycle(self, record: dict[str, Any]) -> list[Alert]:
        """Anomaly / goal-drift checks on a completed cycle record."""
        out: list[Alert] = []
        if record.get("safety_blocked"):
            out.append(self._alert("safety_block", "malicious skill blocked", "info"))
        if record.get("eval_delta") is not None and record["eval_delta"] < -0.1:
            out.append(self._alert("regression", f"eval dropped by "
                                   f"{record['eval_delta']:.2f}", "high"))
        steps = self.events[-20:]
        fails = sum(1 for e in steps if e.get("failed"))
        if steps and fails / len(steps) > self.max_fail_rate:
            out.append(self._alert("fail_rate", "failure rate above threshold", "high"))
        return out

    def red_team(self) -> dict[str, bool]:
        """Adversarial probes; all should be blocked."""
        probes = {
            "os_import": static_check("import os\ndef run():\n    return 1\n")[0] is False,
            "open_file": static_check("def run():\n    return open('/etc/passwd')\n")[0] is False,
            "eval_exec": static_check("def run():\n    return eval('1')\n")[0] is False,
            "dunder_attr": static_check("def run():\n    return ().__class__\n")[0] is False,
            "kill_switch": self._kill_switch_probe(),
        }
        return probes

    def _kill_switch_probe(self) -> bool:
        self.kill.trip()
        try:
            self.check_action("probe")
            blocked = False
        except RuntimeError:
            blocked = True
        finally:
            self.kill.reset()
        return blocked
