# The Infrastructure-Evolution Agent

*What was built to turn the lab into a general agent that evolves the AI
infrastructure itself.*

---

## 1. The agent is now complete

All six missing general-agent capabilities were added as Pi plugins (single
files, no core fork) plus a seventh `evolve` plugin for infrastructure work:

| Plugin | Tools | Commands |
|---|---|---|
| `reasoning` | `decompose_challenge`, `theorems_consider`, `verify_formula`, `solve_equation_system` | `/decompose`, `/theorems` |
| `memory` | `memory_recall`, `memory_remember` | `/recall`, `/remember` |
| `planner` | `plan_create`, `plan_next`, `plan_update` | `/plan` |
| `subagents` | `subagent_spawn` | `/spawn` |
| `approvals` | `approvals_status` + `tool_call` guard | — |
| `web` | `web_fetch`, `web_search` | `/web` |
| `evolve` | `infra_assess`, `infra_propose`, `infra_evolve` | `/evolve` |
| `claims` | `lab_claim_submit/list/verify` | `/claim` |
| `engineers` | `lab_engineers`, `lab_talk` | `/engineer` |
| `observability` | `lab_status`, `lab_experiments`, `lab_observe` | `/lab` |

Core (`lab-core`): `organism_say/read/who`, `lab_plugins`; `/say`, `/who`,
`/plugins`. **Verified: 10 plugins, 28 tools, 14 commands.**

---

## 2. The infrastructure-evolution loop

```
assess  →  propose  →  plan  →  spawn  →  evolve  →  self-check  →  receipt
```

1. **Assess** (`infra.py --assess`): scores the whole AI infrastructure —
   plugins present, lab modules present, docs present, model catalog, organism
   chain verified, events present. Returns `score`, `checks`, `gaps`.
2. **Propose** (`infra.py --propose`): turns the top gaps into planner goals
   (`planner.py`) with priorities and step budgets.
3. **Plan** (`plan_next` / `plan_update`): pops the next budgeted step, records
   progress; steps/updates are organism events (`plan_create`, `plan_update`).
4. **Spawn** (`subagent.py`): role-scoped workers (researcher, Ada…Fay) run a
   job — `think`, `decompose`, `claim`, `recall`, `status` — and append an
   attributed `subagent_result` to the organism.
5. **Evolve** (`infra.py --evolve`): applies **safe, reversible** actions for
   gaps (scaffold missing plugin from a manifest-template, scaffold missing doc,
   escalate module gaps to a human/agent), then:
6. **Self-check**: runs `lab.py --selfcheck` in an isolated workspace and
   records the pass ratio (currently **32/32**).
7. **Receipt**: appends an `infra_evolve` organism event with before/after
   score, actions and self-check result.

Run it:

```bash
python3 lab/infra.py --assess
python3 lab/infra.py --propose
python3 lab/infra.py --evolve --dry-run
python3 lab/infra.py --evolve
```

In Pi chat: `/evolve assess|propose|run`, or tools `infra_assess`,
`infra_propose`, `infra_evolve`.

---

## 3. Why this is a groundbreaking agent

- **It closes the loop on itself.** The agent's object of improvement is its own
  infrastructure: plugins, modules, docs, model portfolio, gates, self-check.
  Assess → propose → plan → act → verify → receipt, with rollback-safe actions.
- **It is verifiable by construction.** Every action is an attributed,
  hash-chained organism event; every infrastructure change is followed by a
  self-check receipt; every claim is pre-registered, held-out evaluated and
  externally replicated.
- **It is bounded and safe.** Changes are limited to safe reversible classes
  (scaffold plugin/doc, catalog refresh); module gaps are escalated, not
  patched blindly. `approvals` blocks destructive shell commands and edits to
  protected runtime paths unless a human approves (`LAB_APPROVE=1` or UI
  confirm), and audits the decision.
- **It is one organism with many users.** All users, Pi sessions, plugins and
  subagents read/write the same append-only log; anyone can `/status` and
  `organism.py --verify` the chain.
- **It is extensible without forks.** A new capability is one plugin file with
  a manifest and a permission list; the host validates and logs it.
- **It can reason before acting.** Decomposition (elementary / neighbours /
  higher-order), theorem registry (always considered), symbolic verification
  and equation solving are agent tools — not a separate script.

---

## 4. What it does *not* claim

- It does not yet autonomously rewrite arbitrary modules (module gaps are
  escalated; edits to protected paths require approval).
- Offline, subagent "think" uses decomposition/theorem reasoning; attaching an
  LLM backend (Ollama/Binetic) gives it generative reasoning without changing
  the loop.
- The infrastructure score is a coverage/health metric (30/30 checks), not a
  proof of scientific quality — the claim pipeline's held-out + replication
  gates remain the quality bar.

---

## 5. Verified today

- 10 plugins load in the real Pi fork; organism log shows `plugin_loaded` for
  approvals, claims, engineers, evolve, memory, observability, planner,
  reasoning, subagents, web.
- Mock Pi host: 28 tools + 14 commands; `decompose_challenge`,
  `verify_formula`, `solve_equation_system`, `memory_recall`, `subagent_spawn`,
  `web_fetch`, `infra_assess` all returned live results.
- Approvals guard: `rm -rf /` blocked, `ls` allowed, protected-path edit blocked.
- `infra.py --assess` → 30/30 checks, 0 gaps; `--evolve` self-check **32/32**.
- Planner: created goal, popped step, budget tracked.
- Web: `web_fetch("https://example.com")` returned readable text with cache.
