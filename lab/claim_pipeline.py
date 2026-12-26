"""Claim verification pipeline — the product MVP.

  submit: claim + config -> pre-register -> sealed held-out eval
          -> independent private-split replication -> signed claim bundle
  verify: re-check a bundle's pre-registration, gate, replication and receipts
  list / show: browse bundles

CLI:
  python3 claim_pipeline.py submit "local rule beats random init on iris_shift"
  python3 claim_pipeline.py list
  python3 claim_pipeline.py show claim-0001
  python3 claim_pipeline.py verify claim-0001
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import stats as S                                    # noqa: E402
from benchmarks import BenchmarkEvaluator, ExternalReplicator  # noqa: E402
from binetic import TorqueReceipts                   # noqa: E402
from integrity import PreRegistrationStore, gate_with_prereg  # noqa: E402

DEFAULT_ROOT = os.path.join(HERE, "lab_workspace")


class ClaimPipeline:
    def __init__(self, root: str = DEFAULT_ROOT, task: str = "iris_shift"):
        self.root = root
        os.makedirs(root, exist_ok=True)
        self.claims_dir = os.path.join(root, "claims")
        os.makedirs(self.claims_dir, exist_ok=True)
        self.evaluator = BenchmarkEvaluator(root, task=task)
        self.prereg = PreRegistrationStore(root)
        self.receipts = TorqueReceipts(os.path.join(root, "receipts"))
        self.replicator = ExternalReplicator(self.evaluator)
        self.task = task

    # ---- helpers ---------------------------------------------------------
    def _claim_id(self) -> str:
        return f"claim-{len(self.list()) + 1:04d}"

    def _task(self):
        return self.evaluator.task

    # ---- submit ----------------------------------------------------------
    def submit(self, claim: str, author: str = "anonymous",
               min_effect: float = 0.05, alpha: float = 0.05,
               seeds: list[int] | None = None, lr: float = 0.2,
               epochs: int = 40) -> dict[str, Any]:
        seeds = seeds or [0, 1, 2, 3, 4]
        cid = self._claim_id()
        t0 = time.time()

        # 1. lock pre-registration BEFORE any evaluation
        prereg = self.prereg.lock(cid, claim, metric="heldout_accuracy",
                                  min_effect=min_effect, alpha=alpha,
                                  seeds=seeds, evaluator=self.task)

        # 2. sealed public-split evaluation
        task = self._task()
        task_eval = self.evaluator
        base_pub, cand_pub, base_models, cand_models = [], [], [], []
        for s in seeds:
            wb, bb = task_eval.fit_baseline(s)
            wc, bc = task_eval.fit_candidate(s, lr=lr, epochs=epochs)
            base_pub.append(task_eval.score_linear(wb, bb)["value"])
            cand_pub.append(task_eval.score_linear(wc, bc)["value"])
            base_models.append([wb, bb])
            cand_models.append([wc, bc])

        cmp = S.compare(base_pub, cand_pub, seed=seeds[0])
        gated = gate_with_prereg(self.prereg, prereg.id, base_pub, cand_pub,
                                 run_time=time.time())
        # 3. independent private-split replication
        replication = self.replicator.replicate(base_models, cand_models,
                                                min_effect=min_effect,
                                                alpha=alpha)

        if gated["promote"] and replication["replicated"]:
            verdict = "VERIFIED"
        elif cmp["effect"] < 0 and cmp["ci_excludes_zero"]:
            verdict = "REFUTED"
        else:
            verdict = "INCONCLUSIVE"

        bundle = {
            "claim_id": cid, "claim": claim, "author": author,
            "created_at": time.time(), "task": self.task,
            "task_source": task.source,
            "params": {"min_effect": min_effect, "alpha": alpha,
                       "seeds": seeds, "lr": lr, "epochs": epochs},
            "prereg": {"id": prereg.id, "locked_hash": prereg.locked_hash,
                       "created_at": prereg.created_at,
                       "metric": prereg.metric},
            "public": {"baseline": base_pub, "candidate": cand_pub,
                       "effect": cmp["effect"], "ci_low": cmp["ci_low"],
                       "ci_high": cmp["ci_high"], "promote": gated["promote"]},
            "replication": replication,
            "verdict": verdict,
            "wall_seconds": round(time.time() - t0, 4),
        }

        # 4. receipts
        r1 = self.receipts.anchor("claim", cid,
                                  {"claim": claim, "verdict": verdict})
        r2 = self.receipts.anchor("bundle", cid,
                                  {"verdict": verdict, "effect": cmp["effect"],
                                   "replicated": replication["replicated"]})
        bundle["receipts"] = {"claim": r1, "bundle": r2}
        bundle["bundle_hash"] = hashlib.sha256(
            json.dumps({k: v for k, v in bundle.items()
                        if k != "bundle_hash"}, sort_keys=True,
                       default=str).encode()).hexdigest()[:16]

        with open(os.path.join(self.claims_dir, f"{cid}.json"), "w") as f:
            json.dump(bundle, f, indent=2, default=str)
        with open(os.path.join(self.claims_dir, f"{cid}.md"), "w") as f:
            f.write(self._markdown(bundle))
        return bundle

    # ---- verify ----------------------------------------------------------
    def verify(self, cid: str) -> dict[str, Any]:
        path = os.path.join(self.claims_dir, f"{cid}.json")
        if not os.path.exists(path):
            return {"ok": False, "error": f"no claim {cid}"}
        with open(path) as f:
            b = json.load(f)
        checks: dict[str, bool] = {}
        p = self.prereg.get(b["prereg"]["id"])
        checks["prereg_exists"] = p is not None
        checks["prereg_valid"] = bool(p and self.prereg.verify(p))
        if p is not None:
            checks["prereg_hash_matches"] = (p.locked_hash == b["prereg"]["locked_hash"])
            checks["prereg_precedes_run"] = (p.created_at <= b["created_at"])
        else:
            checks["prereg_hash_matches"] = False
            checks["prereg_precedes_run"] = False
        g = gate_with_prereg(self.prereg, b["prereg"]["id"],
                             b["public"]["baseline"], b["public"]["candidate"])
        checks["gate_recomputes"] = (bool(g["promote"]) == bool(b["public"]["promote"]))
        rep = S.compare(b["replication"]["baseline"], b["replication"]["candidate"])
        checks["replication_recomputes"] = (
            bool(rep["significant"] and rep["effect"] > b["params"]["min_effect"])
            == bool(b["replication"]["replicated"]))
        checks["receipts_verify"] = bool(self.receipts.verify())
        expected = ("VERIFIED" if (b["public"]["promote"] and b["replication"]["replicated"])
                    else b["verdict"])
        checks["verdict_consistent"] = (expected == b["verdict"])
        return {"ok": all(checks.values()), "claim_id": cid,
                "verdict": b["verdict"], "checks": checks}

    # ---- browse ----------------------------------------------------------
    def list(self) -> list[dict[str, Any]]:
        out = []
        if not os.path.isdir(self.claims_dir):
            return out
        for fn in sorted(os.listdir(self.claims_dir)):
            if fn.endswith(".json"):
                with open(os.path.join(self.claims_dir, fn)) as f:
                    out.append(json.load(f))
        return out

    def get(self, cid: str) -> dict[str, Any] | None:
        path = os.path.join(self.claims_dir, f"{cid}.json")
        if not os.path.exists(path):
            return None
        with open(path) as f:
            return json.load(f)

    @staticmethod
    def _markdown(b: dict[str, Any]) -> str:
        r = b["receipts"]
        badge = {"VERIFIED": "VERIFIED", "REFUTED": "REFUTED",
                 "INCONCLUSIVE": "INCONCLUSIVE"}[b["verdict"]]
        return f"""# Claim Bundle {b['claim_id']}

**Verdict:** `{badge}`  
**Claim:** {b['claim']}  
**Author:** {b['author']}  
**Task:** {b['task']} — {b['task_source']}  
**Created:** {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(b['created_at']))}

## Pre-registration
- id: `{b['prereg']['id']}`
- locked hash: `{b['prereg']['locked_hash']}`
- metric: **{b['prereg']['metric']}**, min effect: {b['params']['min_effect']}, seeds: {b['params']['seeds']}

## Sealed held-out evaluation (public split)
| | mean accuracy |
|---|---|
| baseline (random init) | {stat_mean(b['public']['baseline']):.4f} |
| candidate (local rule) | {stat_mean(b['public']['candidate']):.4f} |

effect **{b['public']['effect']:+.4f}**, 95% CI [{b['public']['ci_low']:+.4f}, {b['public']['ci_high']:+.4f}], promote: **{b['public']['promote']}**

## External replication (private split)
effect **{b['replication']['effect']:+.4f}**, replicated: **{b['replication']['replicated']}**

## Receipts
- claim: `{r['claim'].get('final')}` ({(r['claim'] or {}).get('mode')})
- bundle: `{r['bundle'].get('final')}`
- bundle hash: `{b['bundle_hash']}`

## Verify
```bash
python3 claim_pipeline.py verify {b['claim_id']}
```
"""


def stat_mean(xs: list[float]) -> float:
    return sum(xs) / len(xs) if xs else 0.0


# --------------------------------------------------------------------------
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["submit", "verify", "list", "show"])
    ap.add_argument("arg", nargs="?")
    ap.add_argument("--root", default=DEFAULT_ROOT)
    ap.add_argument("--task", default="iris_shift")
    ap.add_argument("--author", default="anonymous")
    ap.add_argument("--min-effect", type=float, default=0.05)
    ap.add_argument("--seeds", type=int, default=5)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    pipe = ClaimPipeline(args.root, task=args.task)
    if args.cmd == "submit":
        claim = args.arg or "local plasticity rule beats random init"
        b = pipe.submit(claim, author=args.author, min_effect=args.min_effect,
                        seeds=list(range(args.seeds)))
        print(json.dumps(b, indent=2, default=str) if args.json else
              f"{b['claim_id']} -> {b['verdict']} "
              f"(effect {b['public']['effect']:+.3f}, "
              f"replicated={b['replication']['replicated']})")
    elif args.cmd == "verify":
        res = pipe.verify(args.arg)
        print(json.dumps(res, indent=2) if args.json else
              f"{res.get('claim_id')}: ok={res.get('ok')} verdict={res.get('verdict')}")
    elif args.cmd == "list":
        rows = [{"claim_id": b["claim_id"], "verdict": b["verdict"],
                 "effect": b["public"]["effect"],
                 "replicated": b["replication"]["replicated"],
                 "claim": b["claim"][:60]} for b in pipe.list()]
        print(json.dumps(rows, indent=2) if args.json else
              "\n".join(f"{r['claim_id']}  {r['verdict']:12s} {r['effect']:+.3f}  {r['claim']}"
                        for r in rows) or "no claims yet")
    elif args.cmd == "show":
        b = pipe.get(args.arg)
        print(json.dumps(b, indent=2, default=str) if args.json else
              (pipe._markdown(b) if b else "not found"))


if __name__ == "__main__":
    main()
