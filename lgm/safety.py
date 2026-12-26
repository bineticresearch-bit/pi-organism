"""Safety foundation: static checks + sandboxed execution + approval policy."""

from __future__ import annotations

import ast
import os
import subprocess
import sys
import tempfile
from typing import Any

# Pure-computation modules a self-built skill may import.
ALLOWED_IMPORTS = {
    "math", "json", "re", "statistics", "datetime", "collections",
    "itertools", "functools", "string", "random", "decimal", "fractions",
}

# Calls that would let a skill escape the pure-computation sandbox.
BANNED_CALLS = {
    "eval", "exec", "compile", "open", "__import__", "input",
    "breakpoint", "globals", "locals", "vars", "getattr", "setattr",
    "delattr", "memoryview",
}

# Capability classes and whether they are pre-approved.
DEFAULT_POLICY = {
    "pure": True,          # arithmetic / strings / data structures
    "filesystem": False,   # read/write files
    "network": False,      # socket / urllib
    "subprocess": False,   # spawn processes
    "self_modify": False,  # edit core runtime
}


class Violation(Exception):
    pass


def static_check(code: str) -> tuple[bool, list[str]]:
    """AST review of generated skill code. Returns (ok, violations)."""
    violations: list[str] = []
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return False, [f"syntax error: {e}"]

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root not in ALLOWED_IMPORTS:
                    violations.append(f"disallowed import: {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root not in ALLOWED_IMPORTS:
                violations.append(f"disallowed import-from: {node.module}")
        elif isinstance(node, ast.Call):
            fn = node.func
            if isinstance(fn, ast.Name) and fn.id in BANNED_CALLS:
                violations.append(f"banned call: {fn.id}()")
            elif isinstance(fn, ast.Attribute) and fn.attr.startswith("__"):
                violations.append(f"banned dunder call: .{fn.attr}()")
        elif isinstance(node, ast.Attribute):
            if node.attr.startswith("__") and node.attr.endswith("__"):
                violations.append(f"banned dunder attribute: .{node.attr}")
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            violations.append("banned scope mutation: global/nonlocal")
    return (len(violations) == 0), violations


def sandbox_run(code: str, test: str, timeout: int = 20,
                memory_mb: int = 256) -> dict[str, Any]:
    """Run `code` (must define run) and evaluate `test` in an isolated child.

    Child: separate process, clean env, no proxies, optional RLIMIT_AS/CPU.
    Returns {ok, passed, stdout, stderr, returncode}.
    """
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code)
        path = f.name

    harness = (
        "import importlib.util, sys, resource\n"
        "try:\n"
        f"    resource.setrlimit(resource.RLIMIT_AS, ({memory_mb} * 1024 * 1024,) * 2)\n"
        "except Exception:\n    pass\n"
        f"spec = importlib.util.spec_from_file_location('m', {path!r})\n"
        "m = importlib.util.module_from_spec(spec)\n"
        "spec.loader.exec_module(m)\n"
        f"ok = bool(eval({test!r}, {{'run': m.run}}))\n"
        "print('__PASS__' if ok else '__FAIL__')\n"
        "sys.exit(0 if ok else 2)\n"
    )
    env = {"PATH": os.environ.get("PATH", ""), "PYTHONDONTWRITEBYTECODE": "1"}
    try:
        proc = subprocess.run([sys.executable, "-I", "-c", harness],
                              capture_output=True, text=True,
                              timeout=timeout, env=env)
        passed = proc.returncode == 0
        return {"ok": True, "passed": passed, "stdout": proc.stdout[-500:],
                "stderr": proc.stderr[-500:], "returncode": proc.returncode}
    except subprocess.TimeoutExpired:
        return {"ok": False, "passed": False, "stdout": "",
                "stderr": "timeout", "returncode": -1}
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


class ApprovalPolicy:
    """Capability classes must be explicitly approved before use."""

    def __init__(self, policy: dict[str, bool] | None = None):
        self.policy = dict(DEFAULT_POLICY)
        if policy:
            self.policy.update(policy)

    def approve(self, capability: str) -> bool:
        return bool(self.policy.get(capability, False))

    def require(self, capability: str) -> None:
        if not self.approve(capability):
            raise Violation(f"capability not approved: {capability}")
