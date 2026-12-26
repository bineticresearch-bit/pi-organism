# Autonomous Research Lab (built-out)

The ten pillars from the gap analysis, implemented as a working, offline,
stdlib-only lab that runs a closed research loop with receipts.

```
python3 lab.py --reset --cycles 5     # autonomous cycles + report + notebook
python3 lab.py --selfcheck            # 14-pillar verification
```

## Pillars → modules

| # | Pillar | Module | What it does |
|---|---|---|---|
| 1 | Scientific agency | `hypotheses.py` + `llm.py` | proposes/prioritizes hypotheses, stop rule; optional LLM hypothesis generator |
| 2 | Environment access | `capabilities.py` | expiring capability tokens, isolated execution |
| 3 | Knowledge base | `kb.py` | claims linked to experiment evidence + receipts |
| 4 | Statistical rigor | `stats.py` | bootstrap CI, effect size, promotion gate |
| 5 | Parallelism & budgets | `scheduler.py` | priority queue + worker pool + retries + dead letters |
| 6 | Runtime oversight | `oversight.py` | kill switch, anomaly checks, red-team probes, static check |
| 7 | Self-healing | `reliability.py` | retry, failure taxonomy, checkpoint/restore/rollback |
| 8 | Weight-level learning | `learning.py` | local plasticity + hash-chained weight-delta ledger |
| 9 | Multi-agent critique | `critique.py` | blackboard + independent critics (measurable/safety/cost) |
| 10 | Observability | `observability.py` | lineage DAG, metrics summary, auto lab notebook |
| — | Orchestrator | `lab.py` | closed loop tying all pillars together |
| — | Registry | `registry.py` | experiment records, config, metrics, artifacts, receipts |
| — | Verified receipts | `binetic.py` | anchor experiment/claim receipts to Binetic Torque (online) or local hash chain (offline) |
| — | LLM backends | `llm.py` | Ollama / Binetic / none, JSON extraction, auto-detect |

## Closed loop

```
seed/derive hypotheses -> pick highest priority
   -> independent critique (measurable / safety / cost)
   -> create experiment -> schedule job (worker pool)
   -> run local-plasticity experiment (weight-level) -> receipts
   -> stats gate (bootstrap CI on effect)
   -> resolve hypothesis -> write claim + evidence to KB
   -> oversight review + checkpoint
   -> report + lab notebook
```

## Latest run

```
cycles      : 3
wall seconds: 0.0499
experiments : 2
claims      : 2 (2 done)
weight ledger ok: True
red team    : {'os_import': True, 'open_file': True, 'eval_exec': True, 'dunder_attr': True, 'kill_switch': True}
history:
  cycle 1: H-001 -> PROMOTE (effect=0.488889)
  cycle 2: H-002 -> NO-EFFECT (effect=-0.025)
  cycle 3: H-003 -> REJECT (effect=None)
notebook    : lab_workspace/lab_notebook.md
```

- Cycle 1: on-device local rule lifts accuracy from 0.50 → 0.99, CI excludes zero → promoted; claim recorded as *supported*.
- Cycle 2: "more seeds shrink the CI" not supported on bootstrap over this toy → claim *refuted* (negative result kept, not hidden).
- Cycle 3: hypothesis rejected by the independent measurable-critic before any compute is spent.

## Self-check (17/17)

Adds: `llm_hypothesis_parses`, `receipt_anchor_local`, `receipt_chain_verifies`
on top of the original 14 (stats, registry, kb, hypotheses, scheduler,
capabilities, oversight, reliability, weight-learning, critique).

## LLM hypothesis generator + Torque receipts

```bash
# local LLM proposes new hypotheses (parsed from JSON, deduped, clamped)
LGM_BACKEND=ollama OLLAMA_MODEL=llama3.2 python3 lab.py --cycles 5

# anchor experiment + claim receipts to Binetic Torque instead of local chain
export BINETIC_API_KEY=bq_live_...
python3 lab.py --cycles 5
```

- `hypotheses.generate(backend, n)` prompts for `[{statement, domain,
  expected_gain, cost, prior_confidence}]`, extracts JSON, skips duplicates,
  clamps to [0,1]; returns `[]` on any failure (never blocks the loop).
- `TorqueReceipts.anchor(kind, id, payload)` PUTs to
  `https://cloud.binetic.ai/api/torque/objects/lgm-lab/<kind>-<id>.json` when a
  key is present and returns the Torque receipt `{ordinal, fp, final, tip_final,
  root_record}`; offline it writes the same receipt shape to a local hash chain.
  Network/auth errors become `{ok: false, error}` and never crash the lab.

## Artifacts (`lab_workspace/`)

- `experiments/experiments.jsonl` + `index.json` — experiment registry
- `kb/claims.jsonl` — claims with evidence + receipts
- `weights/weight_ledger.jsonl` — hash-chained weight deltas
- `hypotheses/hypotheses.json` — hypothesis ledger
- `blackboard/blackboard.json` — proposals, objections, verdicts
- `checkpoints/checkpoints.jsonl` — resumable state + rollback
- `lab_report.json` — full run report (lineage, metrics, oversight)
- `lab_notebook.md` — auto-generated lab notebook

## Honest scope

This is a **lab kernel**: the scientific loop, gates, and audit trail are real
and exercised on a toy task. "Fully autonomous" here = L2→L3 within a sandbox
and budget: the lab proposes, critiques, runs, gates, records, and self-checks.
It does not yet run open-ended science, real containers/GPUs, or an LLM-driven
hypothesis generator — those are the next upgrades (see
`../autonomous_lab_gap_analysis.md`).

## Engineer chat + observability hub

```bash
python3 engineer_chat.py --list                 # Ada Bram Cy Dee Eli Fay
python3 engineer_chat.py --talk Ada "status?"   # grounded reply from lab state
python3 observability_hub.py --snapshot         # JSON snapshot
python3 observability_hub.py --serve --port 8765  # dashboard at http://127.0.0.1:8765/
```

- `engineer_chat.py` keeps per-engineer threads in `lab_workspace/engineers/`
  and answers from the real `lab_report.json`, foundation report, backlog and
  blackboard (no canned text).
- `observability_hub.py` aggregates lab, team, foundation and pi lifecycle
  events (`observability/pi_events.jsonl`) and serves an auto-refreshing
  dashboard + `/api/snapshot`.
- The pi fork at `../pi-fork/` loads `extensions/lab-bridge/index.js` which
  exposes `lab_status`, `lab_experiments`, `lab_engineers`, `lab_talk`,
  `lab_observe`, `lab_view` as tools and `/lab`, `/engineer`, `/observability`
  as commands, and logs session/tool/agent lifecycle into the observability stream.

## Integrity, decomposition, theorems (added)

| Module | Role |
|---|---|
| `integrity.py` | pre-registration lock (tamper-evident, must precede run) + sealed held-out evaluator + promotion gate |
| `decompose.py` | challenge → elementary properties / relational neighbors / higher-order relations (+typed edges) |
| `theorems.py` | theorem registry + systems of equations (Gaussian elimination, classification) + `consider()` always-considered hook |

Every cycle now: decompose hypothesis → `theorems.consider()` → pre-register →
run → score on sealed held-out split → promote only against locked rule →
receipt. Self-check is **25/25**.

```bash
python3 lab.py --reset --cycles 5
```

## Proof hook + real benchmarks (added)

| Module / data | Role |
|---|---|
| `proof.py` | symbolic polynomial identity check, sampled numeric identity check, linear-system residual/rank verification, Lean/Coq detection |
| `theorems.py` | entries now carry `formal` + `verification`; `verify(id)` / `verify_all()`; "assumed" is reported honestly when no formal statement exists |
| `benchmarks.py` | real datasets: `iris_shift` (Iris setosa vs versicolor, 100 rows) and `digits_38` (digits 3 vs 8, PCA-2D, 357 rows); disjoint train 60% / public 20% / private 20% |
| `datasets/*.json` | embedded real data (stdlib-readable) |
| `advances` in cycle | promotion is scored on the public split; promoted claims are re-scored on the **private replication split** by `ExternalReplicator` |

Latest run: **eval 32/32**, held-out effect 0.52 on `iris_shift`, replication on
the private split = True, theorems verified 3/9 (rest honestly marked assumed).

```bash
python3 lab.py --reset --cycles 5
```

## Model portfolio scan

```bash
python3 hf_scan.py --catalog --save     # curated role-based portfolio -> model_catalog.json
python3 hf_scan.py --scan "reranker"    # HF Hub API query, licence filter, offline fallback
```
See `../model_portfolio.md` and `../product_plan.md`.

## Claim pipeline (product MVP) + terminal console

```bash
# product MVP: submit -> pre-register -> sealed eval -> replicate -> signed bundle
python3 claim_pipeline.py submit "local plasticity rule beats random init on iris_shift"
python3 claim_pipeline.py list
python3 claim_pipeline.py verify claim-0001
python3 claim_pipeline.py show claim-0001

# award-winning terminal UX
python3 console.py                      # interactive TUI
python3 console.py --view claims
python3 console.py --claim claim-0001   # certificate view
python3 console.py --snapshot --width 118
python3 console.py --watch
```

Bundles land in `lab_workspace/claims/<id>.{json,md}`. UI design notes in `UX.md`.


## Organism chat (main experience)

```bash
python3 chat_server.py --port 8787     # one shared organism
python3 chat.py --name alice           # join from a terminal
python3 chat.py --name bob             # another user — same room/history
python3 chat.py --local --once "/status"
```

Chat commands: `/status`, `/who`, `/claim <text>`, `/claim list`,
`/claim verify <id>`, `@Ada <question>`, `/help`. Every message is an
attributed, hash-chained event in `lab_workspace/organism/events.jsonl`.
Design: `ORGANISM.md`.


## General-agent plugins + infrastructure evolution

```bash
cd lab
python3 reasoning_cli.py --decompose "challenge text"
python3 reasoning_cli.py --theorems "bootstrap confidence interval"
python3 memory_cli.py --recall "local plasticity"
python3 planner.py --create "evolve infra" --steps "assess,act,verify"
python3 subagent.py --role Dee --task "is it safe?" --job think
python3 infra.py --assess && python3 infra.py --evolve
```

Plugins under `pi-fork/extensions/lab-core/plugins/`: `reasoning`, `memory`,
`planner`, `subagents`, `approvals`, `web`, `evolve`, `claims`, `engineers`,
`observability`. See `EVOLVE.md`.
