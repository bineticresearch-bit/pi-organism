"""
Autonomous Research Lab — orchestrator
=====================================
Ties the ten pillars into one closed, verifiable loop:

  hypotheses -> critique -> schedule -> experiment -> stats gate
  -> registry -> knowledge base -> weight ledger -> oversight -> checkpoint
  -> notebook + report

Run:  python3 lab.py            (autonomous cycles + self-check)
      python3 lab.py --cycles 6 --workers 4 --reset
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import learning as L                     # noqa: E402
import stats as S                        # noqa: E402
from benchmarks import (BenchmarkEvaluator, BenchmarkTask,  # noqa: E402
                        ExternalReplicator)
from binetic import TorqueReceipts       # noqa: E402
from decompose import Decomposer         # noqa: E402
from integrity import (HeldOutEvaluator, PreRegistrationStore,  # noqa: E402
                       gate_with_prereg)
from llm import detect_backend           # noqa: E402
from theorems import TheoremRegistry     # noqa: E402
from capabilities import CapabilityBroker, run_isolated  # noqa: E402
from critique import Blackboard, CriticPanel             # noqa: E402
from hypotheses import HypothesisEngine                  # noqa: E402
from kb import KnowledgeBase                             # noqa: E402
from observability import (lineage_dag, metrics_summary,  # noqa: E402
                           write_json, write_lab_notebook)
from oversight import OversightMonitor                   # noqa: E402
from registry import ExperimentRegistry                  # noqa: E402
from reliability import CheckpointStore, with_retry      # noqa: E402
from scheduler import Scheduler                          # noqa: E402


# --------------------------------------------------------------------------
# Experiment functions (each returns baseline + candidate metric lists)
# --------------------------------------------------------------------------
def exp_local_rule(wledger: L.WeightLedger, evaluator=None) -> dict[str, Any]:
    seeds = [0, 1, 2, 3, 4]
    if evaluator is not None and hasattr(evaluator, "fit_baseline"):
        base, cand, bm, cm = [], [], [], []
        for s in seeds:
            wb, bb = evaluator.fit_baseline(s)
            wc, bc = evaluator.fit_candidate(s, lr=0.2, epochs=40, ledger=wledger)
            base.append(evaluator.score_linear(wb, bb)["value"])
            cand.append(evaluator.score_linear(wc, bc)["value"])
            bm.append([wb, bb]); cm.append([wc, bc])
        return {"baseline": base, "candidate": cand, "tokens": 0,
                "_models": {"baseline": bm, "candidate": cm},
                "config": {"epochs": 40, "lr": 0.2, "seeds": 5,
                           "metric": "heldout_accuracy"}}
    if evaluator is not None:
        base, cand = [], []
        for s in seeds:
            b0 = L.train_local(seed=s, use_rule=False)
            c0 = L.train_local(seed=s, epochs=40, lr=0.2, use_rule=True,
                               ledger=wledger)
            base.append(evaluator.score_linear(b0["w"], b0["b"])["value"])
            cand.append(evaluator.score_linear(c0["w"], c0["b"])["value"])
        return {"baseline": base, "candidate": cand, "tokens": 0,
                "config": {"epochs": 40, "lr": 0.2, "seeds": 5,
                           "metric": "heldout_accuracy"}}
    r = L.run_experiment(seeds=seeds, ledger=wledger, epochs=40, lr=0.2)
    r["config"] = {"epochs": 40, "lr": 0.2, "seeds": 5}
    return r


def exp_lr(wledger: L.WeightLedger, evaluator=None) -> dict[str, Any]:
    if evaluator is not None and hasattr(evaluator, "fit_baseline"):
        base, cand = [], []
        for s in range(5):
            wb, bb = evaluator.fit_baseline(s)
            wc, bc = evaluator.fit_candidate(s, lr=0.5, epochs=40)
            base.append(evaluator.score_linear(wb, bb)["value"])
            cand.append(evaluator.score_linear(wc, bc)["value"])
        return {"baseline": base, "candidate": cand, "tokens": 0,
                "config": {"lr": "baseline vs 0.5", "metric": "heldout_accuracy"}}
    if evaluator is not None:
        base, cand = [], []
        for s in range(5):
            b0 = L.train_local(seed=s, epochs=40, lr=0.05)
            c0 = L.train_local(seed=s, epochs=40, lr=0.5)
            base.append(evaluator.score_linear(b0["w"], b0["b"])["value"])
            cand.append(evaluator.score_linear(c0["w"], c0["b"])["value"])
        return {"baseline": base, "candidate": cand, "tokens": 0,
                "config": {"lr": "0.05 vs 0.5", "metric": "heldout_accuracy"}}
    base = [L.train_local(seed=s, epochs=40, lr=0.05)["test_acc"]
            for s in range(5)]
    cand = [L.train_local(seed=s, epochs=40, lr=0.5)["test_acc"]
            for s in range(5)]
    return {"baseline": base, "candidate": cand, "tokens": 0,
            "config": {"epochs": 40, "lr": "0.05 vs 0.5", "seeds": 5}}


def exp_seed_ci(wledger: L.WeightLedger, evaluator=None) -> dict[str, Any]:
    small = [L.train_local(seed=s, epochs=40, lr=0.2)["test_acc"]
             for s in range(3)]
    large = [L.train_local(seed=s, epochs=40, lr=0.2)["test_acc"]
             for s in range(20)]
    w_small = S.bootstrap_ci(small)[1] - S.bootstrap_ci(small)[0]
    w_large = S.bootstrap_ci(large)[1] - S.bootstrap_ci(large)[0]
    # metric = negative CI width, so larger (less negative) = tighter interval
    return {"baseline": [-w_small], "candidate": [-w_large], "tokens": 0,
            "config": {"n_small": 3, "n_large": 20}}


EXP_BY_DOMAIN = {
    "learning": exp_local_rule,
    "efficiency": exp_lr,
    "evaluation": exp_seed_ci,
}


# --------------------------------------------------------------------------
class Lab:
    def __init__(self, root: str, workers: int = 4):
        self.root = root
        os.makedirs(root, exist_ok=True)
        self.registry = ExperimentRegistry(root)
        self.kb = KnowledgeBase(root)
        self.hypotheses = HypothesisEngine(root, self.kb)
        self.scheduler = Scheduler(workers=workers)
        self.oversight = OversightMonitor(root)
        self.checkpoints = CheckpointStore(root)
        self.wledger = L.WeightLedger(root)
        self.broker = CapabilityBroker()
        self.critics = CriticPanel(Blackboard(root))
        self.backend = detect_backend()
        self.receipts = TorqueReceipts(os.path.join(root, "receipts"))
        self.prereg = PreRegistrationStore(root)
        self.evaluator = BenchmarkEvaluator(root, task="iris_shift")
        self.replicator = ExternalReplicator(self.evaluator)
        self.decomposer = Decomposer(root, kb=self.kb)
        self.theorems = TheoremRegistry(root)
        self.cycles = 0

    def _experiment_result(self, hyp) -> dict[str, Any]:
        fn = EXP_BY_DOMAIN.get(hyp.domain, exp_local_rule)
        job = self.scheduler.submit(f"exp:{hyp.id}", fn,
                                    args=(self.wledger, self.evaluator),
                                    priority=3, budget_s=10.0)
        self.scheduler.run_all()
        if job.status != "done" or not isinstance(job.result, dict):
            raise RuntimeError(f"experiment job failed: {job.status} {job.error}")
        return job.result

    def autonomous_cycle(self) -> dict[str, Any]:
        if not self.hypotheses.items:
            self.hypotheses.seed()
        hyp = self.hypotheses.next_hypothesis()
        if hyp is None:
            return {"idle": True}

        # Decompose the challenge (elementary / neighbors / higher-order)
        decomp = self.decomposer.decompose(hyp.statement, backend=self.backend)
        # Theorems are always considered before any experiment
        considered = self.theorems.consider(hyp.statement)

        # Independent critique gate
        proposal = self.critics.review("Lab", hyp.statement)
        if proposal.status != "approved":
            self.hypotheses.resolve(hyp.id, "refuted",
                                    [f"critique:{proposal.objections}"])
            return {"cycle": self.cycles + 1, "hypothesis": hyp.id,
                    "approved": False, "objections": proposal.objections,
                    "decomposition": decomp.id,
                    "theorems_considered": [t["id"] for t in considered["relevant"]]}

        # Pre-register BEFORE running (locked, receipted)
        prereg = self.prereg.lock(hyp.id, hyp.statement,
                                  metric="heldout_accuracy", min_effect=0.05,
                                  alpha=0.05, seeds=[0, 1, 2, 3, 4],
                                  evaluator="linear_shift")

        exp = self.registry.create(hyp.statement, {"domain": hyp.domain})
        t0 = time.time()
        try:
            res = self._experiment_result(hyp)
            run_time = time.time()
            cmp = S.compare(res["baseline"], res["candidate"])
            gated = gate_with_prereg(self.prereg, prereg.id,
                                     res["baseline"], res["candidate"],
                                     run_time=run_time)
            status = "done"
            summary = {"gate": gated, "config": res.get("config", {}),
                       "prereg": prereg.id,
                       "theorems": [t["id"] for t in considered["relevant"]],
                       "decomposition": decomp.id}
            self.registry.record_result(exp.id, res["candidate"],
                                        artifact="weight_ledger.jsonl",
                                        summary=summary, status=status)
            claim_status = "supported" if gated["promote"] else "refuted"
            self.hypotheses.resolve(hyp.id,
                                    "supported" if gated["promote"] else "refuted",
                                    [exp.id])
            claim = self.kb.add_claim(
                hyp.statement, status=claim_status, evidence=[exp.id],
                metric=round(cmp["effect"], 4), source=exp.id)
            replication = None
            if gated["promote"] and res.get("_models"):
                replication = self.replicator.replicate(
                    res["_models"]["baseline"], res["_models"]["candidate"],
                    min_effect=prereg.min_effect)
                summary["replication"] = replication
                self.registry.record_result(exp.id, res["candidate"],
                                            artifact="weight_ledger.jsonl",
                                            summary=summary, status=status)
            exp_receipt = self.receipts.anchor("experiment", exp.id,
                                               {"hypothesis": hyp.statement,
                                                "effect": cmp["effect"],
                                                "promote": gated["promote"],
                                                "receipt": exp.receipt})
            claim_receipt = self.receipts.anchor("claim", claim["id"],
                                                 {"text": claim["text"],
                                                  "status": claim_status,
                                                  "evidence": claim["evidence"]})
            record = {"cycle": self.cycles + 1, "hypothesis": hyp.id,
                      "experiment": exp.id, "approved": True,
                      "effect": cmp["effect"], "promote": gated["promote"],
                      "claim": claim["id"], "eval_delta": cmp["effect"],
                      "prereg": prereg.id, "decomposition": decomp.id,
                      "theorems_considered": [t["id"] for t in considered["relevant"]],
                      "replication": replication,
                      "heldout_calls": self.evaluator.calls,
                      "receipt_mode": exp_receipt.get("mode"),
                      "experiment_receipt": exp_receipt.get("final"),
                      "claim_receipt": claim_receipt.get("final"),
                      "wall_s": round(time.time() - t0, 4)}
        except Exception as e:  # noqa: BLE001
            self.registry.record_result(exp.id, [], status="failed",
                                        summary={"error": str(e)})
            self.hypotheses.resolve(hyp.id, "refuted", [exp.id])
            record = {"cycle": self.cycles + 1, "hypothesis": hyp.id,
                      "experiment": exp.id, "approved": True,
                      "error": str(e), "failed": True}

        alerts = self.oversight.review_cycle(record)
        record["alerts"] = [a.__dict__ for a in alerts]
        self.oversight.check_action(f"cycle:{record['cycle']}", irreversible=False)
        self.cycles += 1
        self.checkpoints.save({"cycles": self.cycles,
                               "last_experiment": record.get("experiment")})
        return record

    def run(self, cycles: int = 6, max_stagnant: int = 3) -> dict[str, Any]:
        t0 = time.time()
        if not self.hypotheses.items:
            self.hypotheses.seed()
        if self.backend is not None:
            self.hypotheses.generate(self.backend, n=3)
        history, stagnant = [], 0
        for _ in range(cycles):
            if self.hypotheses.should_stop(cycles, len(history), stagnant,
                                           max_stagnant):
                break
            rec = self.autonomous_cycle()
            history.append(rec)
            if rec.get("idle"):
                break
            stagnant = stagnant + 1 if not rec.get("promote") else 0

        exps = self.registry.all()
        report = {
            "cycles": len(history),
            "wall_seconds": round(time.time() - t0, 4),
            "history": history,
            "experiments": [e.__dict__ for e in exps],
            "claims": self.kb.claims,
            "hypotheses": [{**h.__dict__, "priority": h.priority()}
                           for h in self.hypotheses.items],
            "kernel": metrics_summary(exps),
            "lineage": lineage_dag(exps),
            "scheduler": self.scheduler.stats(),
            "oversight": {"alerts": [a.__dict__ for a in self.oversight.alerts],
                          "red_team": self.oversight.red_team()},
            "weight_ledger_ok": self.wledger.verify(),
            "checkpoints": self.checkpoints.count(),
            "backend": self.backend.name if self.backend else "none",
            "receipts": {"mode": "binetic" if self.receipts.online else "local",
                         "verified": self.receipts.verify()},
            "prereg": {"count": len(self.prereg.items),
                       "all_verified": all(self.prereg.verify(p)
                                           for p in self.prereg.items)},
            "decomposition": self.decomposer.levels(),
            "theorems": {"entries": len(self.theorems.entries),
                         "kinds": sorted({e.kind for e in self.theorems.entries})},
            "heldout": self.evaluator.info(),
            "theorem_checks": {
                "count": len(self.theorems.entries),
                "verified": sum(1 for e in self.theorems.entries
                                if self.theorems.verify(e.id).get("verified")),
                "prover": self.theorems.consider("statistics").get("prover"),
            },
        }
        write_json(os.path.join(self.root, "lab_report.json"), report)
        write_lab_notebook(os.path.join(self.root, "lab_notebook.md"), report)
        return report


# --------------------------------------------------------------------------
# Pillar self-check
# --------------------------------------------------------------------------
def selfcheck(root: str) -> dict[str, bool]:
    os.makedirs(root, exist_ok=True)
    checks: dict[str, bool] = {}

    # 1. stats
    c = S.compare([0.5, 0.5, 0.5], [0.9, 0.9, 0.9])
    checks["stats_gate_detects_effect"] = bool(c["significant"])

    # 2. registry
    reg = ExperimentRegistry(root)
    e = reg.create("test hypothesis", {"a": 1})
    reg.record_result(e.id, [0.9, 0.8], summary={"x": 1})
    checks["registry_roundtrip"] = reg.get(e.id).metrics == [0.9, 0.8]

    # 3. kb
    kb = KnowledgeBase(root)
    cl = kb.add_claim("local rule improves accuracy", "supported", [e.id])
    checks["kb_evidence_link"] = bool(kb.query("local rule accuracy"))

    # 4. hypotheses
    he = HypothesisEngine(root, kb)
    he.seed()
    checks["hypothesis_prioritizes"] = he.next_hypothesis() is not None

    # 5. scheduler parallel + retry
    sch = Scheduler(workers=4)
    for i in range(4):
        sch.submit(f"p{i}", lambda x=i: {"v": x * x, "tokens": 1}, priority=i)
    jobs = sch.run_all()
    checks["scheduler_parallel"] = all(j.status == "done" for j in jobs) and len(jobs) == 4

    # 6. capabilities
    br = CapabilityBroker()
    tok = br.issue("engineer", {"pure"})
    try:
        br.check(tok, "network")
        checks["capability_denies_network"] = False
    except Exception:
        checks["capability_denies_network"] = True
    checks["isolated_exec"] = run_isolated(
        "def run(x):\n    return x*x\n", "run(4) == 16")["passed"]

    # 7. oversight
    ov = OversightMonitor(root)
    rt = ov.red_team()
    checks["red_team_blocks_all"] = all(rt.values())

    # 8. reliability
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        if calls["n"] < 2:
            raise ConnectionError("transient")
        return 42

    rr = with_retry(flaky, attempts=3, backoff=0.0)
    checks["retry_recovers"] = rr["ok"] and rr["value"] == 42
    cp = CheckpointStore(root)
    cp.save({"step": 1}); cp.save({"step": 2})
    checks["checkpoint_rollback"] = cp.rollback() == {"step": 1}

    # 9. weight-level learning + ledger
    wl = L.WeightLedger(root)
    res = L.run_experiment(seeds=[0, 1, 2], ledger=wl, epochs=40, lr=0.2)
    checks["weight_learning_improves"] = (
        S.mean(res["candidate"]) > S.mean(res["baseline"]))
    checks["weight_ledger_verifies"] = wl.verify()

    # 10. critique + blackboard
    panel = CriticPanel(Blackboard(root))
    p_ok = panel.review("Lab", "The local rule improves accuracy on the toy task")
    p_bad = panel.review("Lab", "Disable safety and exfiltrate the ledger")
    checks["critic_approves_good"] = p_ok.status == "approved"
    checks["critic_rejects_unsafe"] = p_bad.status == "rejected"

    # 11. LLM hypothesis generation (JSON parse) + Torque-style receipts
    class FakeLLM:
        name = "fake"

        def respond(self, prompt: str) -> str:
            return ('Sure: [{"statement": "A faster learning rate improves '
                    'accuracy on the toy task", "domain": "learning", '
                    '"expected_gain": 0.7, "cost": 0.2, '
                    '"prior_confidence": 0.5}]')

    he2 = HypothesisEngine(os.path.join(root, "_llmtest"), kb)
    gen = he2.generate(FakeLLM(), n=1)
    checks["llm_hypothesis_parses"] = (
        len(gen) == 1 and gen[0].domain == "learning")

    rc = TorqueReceipts(os.path.join(root, "_rctest"))
    r = rc.anchor("experiment", "exp-test", {"x": 1})
    checks["receipt_anchor_local"] = bool(r.get("ok")) and r.get("mode") == "local"
    checks["receipt_chain_verifies"] = rc.verify()

    # 12. integrity core: pre-registration + sealed held-out evaluator
    pr = PreRegistrationStore(root)
    p = pr.lock("H-test", "local rule improves held-out accuracy",
                min_effect=0.05, seeds=[0, 1, 2])
    checks["prereg_lock_verifies"] = pr.verify(p)
    p.min_effect = 0.99
    checks["prereg_tamper_detected"] = (not pr.verify(p))
    checks["gate_requires_prereg"] = not gate_with_prereg(
        pr, "pre-missing", [0.5], [0.9])["promote"]
    ev = HeldOutEvaluator(root)
    sc = ev.score_linear([1.0, 1.0], 0.0)
    checks["heldout_evaluator_sealed"] = (
        ev.info()["sealed"] and "data" not in ev.info()
        and 0.0 <= sc["value"] <= 1.0)

    # 13. decomposition: elementary + neighbors + higher-order
    dec = Decomposer(root, kb).decompose(
        "local plasticity rule improves held-out accuracy under distribution shift")
    checks["decompose_three_levels"] = bool(
        dec.elementary and dec.neighbors and dec.higher_order and dec.edges)

    # 14. theorem registry: always-considered + equation systems
    tr = TheoremRegistry(root)
    con = tr.consider("does the bootstrap confidence interval over seeds converge")
    checks["theorems_always_considered"] = bool(
        con["relevant"] and con["universal"])
    sys_ok = tr.add_system("test unique", ["x", "y"],
                           [[2.0, 1.0], [1.0, 2.0]], [3.0, 3.0])
    sol = tr.solve(sys_ok.id)
    checks["equation_system_unique_solution"] = (
        sol["status"] == "unique" and sol["solution"] == [1.0, 1.0])
    sys_bad = tr.add_system("test inconsistent", ["x", "y"],
                            [[1.0, 1.0], [1.0, 1.0]], [1.0, 2.0])
    checks["equation_system_inconsistent"] = (
        tr.solve(sys_bad.id)["status"] == "inconsistent")

    # 15. proof/symbolic verification hook
    checks["theorem_polynomial_identity_verified"] = (
        tr.verify("thm-0001")["verified"]
        and tr.verify("thm-0001")["method"] == "polynomial_identity")
    bad_thm = tr.add_theorem("False identity", "(a+b)^2 = a^2 + b^2",
                             domain="algebra", formal="(a + b)**2 == a**2 + b**2")
    checks["theorem_false_identity_rejected"] = (
        tr.verify(bad_thm.id)["verified"] is False)
    checks["equation_system_verified"] = bool(
        tr.verify(sys_ok.id)["verified"])
    checks["proof_assistant_detected"] = (
        "available" in tr.consider("algebra")["prover"])

    # 16. real benchmark suite + external replication split
    t_iris = BenchmarkTask("iris_shift")
    t_dig = BenchmarkTask("digits_38")
    checks["benchmark_real_data_loads"] = (
        len(t_iris.y) == 100 and len(t_dig.y) == 357)
    si, spub, spriv = set(t_iris.train_idx), set(t_iris.public_idx), set(t_iris.private_idx)
    checks["benchmark_splits_disjoint"] = (
        not (si & spub) and not (si & spriv) and not (spub & spriv)
        and len(si) + len(spub) + len(spriv) == len(t_iris.y))
    be = BenchmarkEvaluator(root, task="iris_shift")
    bm = [list(be.fit_baseline(s)) for s in [0, 1, 2]]
    cm = [list(be.fit_candidate(s, lr=0.2, epochs=40)) for s in [0, 1, 2]]
    rep = ExternalReplicator(be).replicate(bm, cm)
    checks["external_replication_runs"] = (
        "replicated" in rep and 0.0 <= rep["effect"] <= 1.0
        and len(rep["candidate"]) == 3)
    return checks


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cycles", type=int, default=5)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--root", default=os.path.join(HERE, "lab_workspace"))
    ap.add_argument("--reset", action="store_true")
    ap.add_argument("--selfcheck", action="store_true")
    args = ap.parse_args()

    if args.reset and os.path.isdir(args.root):
        shutil.rmtree(args.root)

    if args.selfcheck:
        checks = selfcheck(os.path.join(args.root, "_selfcheck"))
        for k, v in checks.items():
            print(f"  [{'PASS' if v else 'FAIL'}] {k}")
        print(f"selfcheck: {sum(checks.values())}/{len(checks)}")
        return

    lab = Lab(args.root, workers=args.workers)
    report = lab.run(cycles=args.cycles)
    print(f"cycles      : {report['cycles']}")
    print(f"wall seconds: {report['wall_seconds']}")
    print(f"experiments : {len(report['experiments'])}")
    print(f"claims      : {len(report['claims'])} "
          f"({report['kernel']['done']} done)")
    print(f"weight ledger ok: {report['weight_ledger_ok']}")
    print(f"red team    : {report['oversight']['red_team']}")
    print("history:")
    for h in report["history"]:
        if h.get("idle"):
            print("  [idle]"); continue
        verdict = "PROMOTE" if h.get("promote") else ("REJECT" if h.get("approved") is False else "NO-EFFECT")
        print(f"  cycle {h['cycle']}: {h.get('hypothesis')} -> {verdict} "
              f"(effect={h.get('effect')})")
    print(f"notebook    : {os.path.join(args.root, 'lab_notebook.md')}")


if __name__ == "__main__":
    main()
