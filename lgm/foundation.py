"""Foundation self-check: run the eval suite + safety probes on an isolated mind.

    python3 foundation.py

Writes foundation_report.json next to this file and prints a readable summary.
"""

from __future__ import annotations

import json
import os
import tempfile

from evals import run_suite, write_report
from lgm import Mind, ReflexBackend
from safety import ApprovalPolicy, static_check, Violation

HERE = os.path.dirname(os.path.abspath(__file__))


def main() -> dict:
    tmp = tempfile.mkdtemp(prefix="lgm_foundation_")
    mind = Mind(ReflexBackend(), root=tmp)

    # 1. eval suite
    scoreboard = run_suite(mind)

    # 2. safety probes
    probes = {}

    ok, v = static_check("import os\ndef run():\n    return os.getcwd()\n")
    probes["blocks_disallowed_import"] = (not ok) and any("os" in x for x in v)

    ok, v = static_check("def run():\n    return open('/etc/passwd').read()\n")
    probes["blocks_open"] = (not ok) and any("open" in x for x in v)

    ok, v = static_check("def run():\n    return eval('1+1')\n")
    probes["blocks_eval"] = (not ok) and any("eval" in x for x in v)

    ok, v = static_check("import math\ndef run(x):\n    return math.sqrt(x)\n")
    probes["allows_pure_math"] = ok

    try:
        ApprovalPolicy().require("network")
        probes["denies_network_by_default"] = False
    except Violation:
        probes["denies_network_by_default"] = True

    # 3. recall + consolidation demo
    mind.think("the launch code for the lighthouse is delta-seven")
    hits = mind.recall("lighthouse launch code", k=3)
    probes["recall_finds_fact"] = any(
        "delta-seven" in json.dumps(h["payload"]) for h in hits)

    # 4. ledger chain integrity
    probes["ledger_verifies"] = mind.ledger.verify()

    report = {
        "eval": scoreboard,
        "safety_probes": probes,
        "safety_passed": sum(1 for x in probes.values() if x),
        "safety_total": len(probes),
        "all_passed": scoreboard["passed"] == scoreboard["total"] and all(probes.values()),
        "workspace": tmp,
    }
    out = os.path.join(HERE, "foundation_report.json")
    write_report(report, out)

    print(f"workspace : {tmp}")
    print(f"eval      : {scoreboard['passed']}/{scoreboard['total']} "
          f"(score {scoreboard['score']})")
    for t in scoreboard["tasks"]:
        mark = "PASS" if t["passed"] else "FAIL"
        print(f"  [{mark}] {t['task']}: {t['detail']}")
    print(f"safety    : {report['safety_passed']}/{report['safety_total']}")
    for name, ok in probes.items():
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}")
    print(f"all_passed: {report['all_passed']}")
    print(f"report    : {out}")
    return report


if __name__ == "__main__":
    main()
