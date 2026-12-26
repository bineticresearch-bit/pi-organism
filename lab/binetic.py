"""Verify-on-read receipts: anchor lab state to Binetic Torque (or local chain).

Online: append-only Torque namespace pages (needs BINETIC_API_KEY).
Offline: a local hash-chained ledger with the same receipt shape.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from typing import Any

API_BASE = "https://cloud.binetic.ai"


class TorqueReceipts:
    def __init__(self, root: str, api_key: str | None = None,
                 namespace: str = "lgm-lab"):
        self.root = root
        os.makedirs(root, exist_ok=True)
        self.api_key = api_key or os.environ.get("BINETIC_API_KEY", "")
        self.namespace = namespace
        self.local_path = os.path.join(root, "_receipts.jsonl")
        self._tip = ""
        if os.path.exists(self.local_path):
            with open(self.local_path) as f:
                lines = [l for l in f if l.strip()]
                if lines:
                    self._tip = json.loads(lines[-1])["final"]

    @property
    def online(self) -> bool:
        return bool(self.api_key)

    def _local_fp(self, text: str) -> str:
        return hashlib.sha256(text.encode()).hexdigest()[:16]

    def anchor(self, kind: str, item_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Append a receipt for a lab artifact; returns its receipt."""
        body = json.dumps({"kind": kind, "id": item_id, "payload": payload,
                           "t": time.time()}, sort_keys=True, separators=(",", ":"))
        if self.online:
            try:
                key = f"{self.namespace}/{kind}-{item_id}.json"
                req = urllib.request.Request(
                    f"{API_BASE}/api/torque/objects/{key}", data=body.encode(),
                    method="PUT",
                    headers={"authorization": f"Bearer {self.api_key}",
                             "content-type": "application/json"})
                with urllib.request.urlopen(req, timeout=45) as r:
                    resp = json.loads(r.read())
                recs = resp.get("receipts", [{}])
                return {"mode": "binetic", "ok": True,
                        "ordinal": recs[0].get("ordinal"),
                        "fp": recs[0].get("fp"),
                        "final": recs[0].get("final"),
                        "tip_final": resp.get("tip_final"),
                        "root_record": resp.get("root_record", "")}
            except (urllib.error.URLError, urllib.error.HTTPError, KeyError, ValueError) as e:
                return {"mode": "binetic", "ok": False, "error": str(e)}
        # offline: local hash-chained stand-in with the same receipt shape
        seq = 0
        if os.path.exists(self.local_path):
            with open(self.local_path) as f:
                seq = sum(1 for l in f if l.strip())
        rec = {"seq": seq, "kind": kind, "id": item_id, "prev": self._tip,
               "ts": time.time(), "payload": payload}
        rec["final"] = self._local_fp(self._tip + json.dumps(rec, sort_keys=True))
        with open(self.local_path, "a") as f:
            f.write(json.dumps(rec, separators=(",", ":")) + "\n")
        self._tip = rec["final"]
        return {"mode": "local", "ok": True, "ordinal": seq,
                "fp": rec["final"], "final": rec["final"]}

    def verify(self) -> bool:
        if self.online or not os.path.exists(self.local_path):
            return True
        tip = ""
        with open(self.local_path) as f:
            for line in f:
                if not line.strip():
                    continue
                rec = json.loads(line)
                if rec.get("prev") != tip:
                    return False
                body = {k: v for k, v in rec.items() if k != "final"}
                if self._local_fp(rec["prev"] + json.dumps(body, sort_keys=True)) != rec["final"]:
                    return False
                tip = rec["final"]
        return True
