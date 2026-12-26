"""Tiered capability runtime: capability tokens, expiry, approval, isolated execution."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from typing import Any

PURE, FILESYSTEM, SUBPROCESS, NETWORK, GPU, SELF_MODIFY = (
    "pure", "filesystem", "subprocess", "network", "gpu", "self_modify")

ALL_CAPABILITIES = {PURE, FILESYSTEM, SUBPROCESS, NETWORK, GPU, SELF_MODIFY}


@dataclass
class CapabilityToken:
    holder: str
    capabilities: set[str]
    expires_at: float
    issued_at: float = field(default_factory=time.time)

    def valid(self) -> bool:
        return time.time() < self.expires_at


class CapabilityError(Exception):
    pass


class CapabilityBroker:
    """Issues expiring tokens; denies any capability not explicitly granted."""

    def __init__(self, default_ttl: float = 300.0):
        self.ttl = default_ttl
        self.tokens: list[CapabilityToken] = []

    def issue(self, holder: str, capabilities: set[str],
              ttl: float | None = None) -> CapabilityToken:
        unknown = capabilities - ALL_CAPABILITIES
        if unknown:
            raise CapabilityError(f"unknown capabilities: {unknown}")
        tok = CapabilityToken(holder=holder, capabilities=set(capabilities),
                              expires_at=time.time() + (ttl or self.ttl))
        self.tokens.append(tok)
        return tok

    def check(self, token: CapabilityToken, capability: str) -> None:
        if not token.valid():
            raise CapabilityError("capability token expired")
        if capability not in token.capabilities:
            raise CapabilityError(
                f"{token.holder} denied capability: {capability}")

    def revoke(self, holder: str) -> int:
        n = 0
        for t in self.tokens:
            if t.holder == holder and t.valid():
                t.expires_at = 0
                n += 1
        return n


def run_isolated(code: str, test: str, timeout: int = 15,
                 memory_mb: int = 256) -> dict[str, Any]:
    """Run pure code in a separate interpreter (clean env, RLIMIT_AS)."""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code)
        path = f.name
    harness = (
        "import importlib.util, sys, resource\n"
        "try:\n"
        f"    resource.setrlimit(resource.RLIMIT_AS, ({memory_mb} * 1024 * 1024,) * 2)\n"
        "except Exception:\n    pass\n"
        f"spec = importlib.util.spec_from_file_location('m', {path!r})\n"
        "m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)\n"
        f"ok = bool(eval({test!r}, {{'run': m.run}}))\n"
        "print('__PASS__' if ok else '__FAIL__')\n"
        "sys.exit(0 if ok else 2)\n"
    )
    env = {"PATH": os.environ.get("PATH", ""), "PYTHONDONTWRITEBYTECODE": "1"}
    try:
        proc = subprocess.run([sys.executable, "-I", "-c", harness],
                              capture_output=True, text=True,
                              timeout=timeout, env=env)
        return {"ok": True, "passed": proc.returncode == 0,
                "stdout": proc.stdout[-400:], "stderr": proc.stderr[-400:]}
    except subprocess.TimeoutExpired:
        return {"ok": False, "passed": False, "stdout": "", "stderr": "timeout"}
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass
