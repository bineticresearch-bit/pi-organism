# LGM — Local General Mind (v0 seed, self-building)

A **local, self-building cognitive runtime**: an append-only memory, a loop that perceives/thinks/acts/reflects, and a capability registry the mind can **author, test, and register itself** — with a verifiable receipt for every change.

Runs on commodity hardware with only the Python standard library. Offline it runs a deterministic reflex backend; attach a local LLM (Ollama) or the stateful Binetic endpoint for generative cognition.

---

## What "general mind" means here (honest scope)

This is a **seed architecture**, not AGI. It instantiates the three properties the earlier blueprint argued for:

1. **Persistent local state** — append-only, chained memory (`memory.jsonl`), never rewritten.
2. **A closed cognitive loop** — `perceive → think → act → reflect`, every step leaving a receipt.
3. **Bounded self-construction** — the mind creates new capabilities as modules, they must pass a self-test in a subprocess before they become usable, and the core runtime is never self-modified.

"General" is the design target (one loop + pluggable backends + composable skills); generality grows as skills and backends are added, not by rewriting the core.

---

## The loop

```
perceive(text) ──► Ledger.append("perceive", ...)         # receipt
      │
      ▼
think(prompt) ──► backend.respond(prompt, skill_names)   # reflex | ollama | binetic
      │                    │
      │                    └─► Ledger.append("think", ...)
      ▼
act(skill, **kw) ──► skills.load(skill)(**kw)            # dynamic import
      │
      ▼
reflect() ──► tail of the append-only ledger
```

## Self-build pipeline

```
code + test ──► skills/_staging/<name>.py
                 │
                 ├─ subprocess: import module, evaluate TEST expression (truthy = pass)
                 │        pass? ──► move to skills/<name>.py
                 │                 ──► register in manifest.json
                 │                 ──► Ledger.append("self_build"), Ledger.append("register")
                 └─ fail?  ──► stays in _staging (not loadable); failure receipt recorded
```

Two entry points:

- `mind.self_build(name, code, test, description)` — deterministic, exact.
- `mind.build_from_description(name, description)` — asks a generative backend (`OllamaBackend` / `BineticBackend`) for a fenced code block + `TEST:` line, parses, then runs the same bounded pipeline.

---

## Run

```bash
cd lgm
python3 lgm.py
```

Offline demo (tested): the mind thinks, **builds `sum_squares` itself**, tests it, registers it, and uses it:

```
== think ==
backend: reflex
reply : LGM online. Skills available: (none yet). What shall I build?

== self-build ==
{"ok": true, "name": "sum_squares", "receipt": {"seq": 2, "final": "..."}}
act result: 30
skills: ['sum_squares']

== reflect (memory tail) ==
0 perceive  ...
1 think     ...
2 self_build ...
3 register  ...
4 act       ...
```

### Attach a real local mind

```python
from lgm import Mind, OllamaBackend, BineticBackend

mind = Mind(OllamaBackend(model="llama3.2"))          # local LLM
# mind = Mind(BineticBackend())                        # needs BINETIC_API_KEY
r = mind.build_from_description("word_stats", "count words and characters of a string")
out = mind.act("word_stats", s="hello world")
```

---

## Files

## Foundation layer

Run the self-check:

```bash
cd lgm && python3 foundation.py
```

It spins up an isolated mind in a temp workspace and checks: the eval suite,
the safety probes, recall, and ledger integrity. Latest result: **eval 5/5,
safety 7/7, all_passed=True** → `foundation_report.json`.

| Module | Role |
|---|---|
| `ledger.py` | append-only, hash-chained memory; `verify()` recomputes the chain |
| `memory.py` | `Memory.recall(query, k)` idf-weighted retrieval + `consolidate()` |
| `safety.py` | `static_check(code)` AST review, `sandbox_run(code, test)`, `ApprovalPolicy` |
| `evals.py` | fixed task suite + `run_suite(mind)` scoreboard |
| `foundation.py` | runs evals + safety probes, writes `foundation_report.json` |

### Files

| File | Role |
|---|---|
| `lgm.py` | runtime: `SkillRegistry`, backends, `Mind` |
| `memory.jsonl` | append-only chained memory with receipts (created at run) |
| `manifest.json` | registry of self-built skills and their receipts |
| `skills/` | live self-authored capabilities |
| `skills/_staging/` | candidates awaiting self-test |

---

## Safety bounds (by construction)

- Self-modification is **limited to authoring skills** under `skills/`; the core runtime is not writable by the mind.
- Generated code passes an **AST static check** first: imports restricted to a pure-computation allowlist (`math`, `json`, `re`, `statistics`, ...), banned calls (`eval`, `exec`, `open`, `__import__`, dunder access, ...).
- A skill becomes usable **only after** it passes its own expression test in an isolated subprocess (`-I`, clean env, RLIMIT_AS, 20 s timeout).
- Capability classes (`pure`, `filesystem`, `network`, `subprocess`, `self_modify`) are denied by default via `ApprovalPolicy`.
- Every perception, thought, action, build, and registration is an append-only chained record — the history can be audited and never rewritten.
- `self_build` never overwrites an existing skill file silently: re-registering the same name replaces the file only after a passing test and records a new receipt.

---

## Where this goes next

- **Skill composition**: let skills call other skills by name through the mind (`ctx`), so the registry becomes a growing capability graph.
- **Memory recall**: retrieval over `memory.jsonl` (embedding or keyword) so `think` conditions on the mind's own past.
- **Backend routing**: choose reflex vs Ollama vs Binetic per query (cheap reflex first, escalate when uncertain).
- **Binetic receipts**: replace the local hash chain with Torque append-only pages so self-build receipts are globally verifiable.
