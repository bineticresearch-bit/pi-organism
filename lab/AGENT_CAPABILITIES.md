# Does It Include General Agent Capabilities?

> **Update:** all six gaps below were subsequently closed as plugins (`reasoning`,
> `memory`, `planner`, `subagents`, `approvals`, `web`) plus `evolve` for
> infrastructure evolution. See `EVOLVE.md`. Current: 10 plugins, 28 tools, 14
> commands, infra assess 30/30, self-check 32/32.

**Short answer: partially — the Pi runtime gives a real general agent loop and
OS-level tools; the lab plugins add organism chat, claims, engineers and
observability; but the full "general agent" surface (web, memory tools, planner,
subagents, approvals, theorem/decompose tools) is not wired yet.**

---

## What the Pi fork already provides (from the runtime, not our code)

| Capability | Present | Evidence |
|---|---|---|
| Agent loop (ReAct-style: model → tool calls → observations → continue) | ✅ | `docs/how-pi-works.md` |
| Built-in OS tools: `bash`, `read`, `write`, `edit`, `find`, `grep`, `ls`, `powershell` | ✅ | `dist/core/tools/` |
| Persistent session tree, branching, fork/resume, compaction | ✅ | session format docs |
| Skills (on-demand instructions), prompt templates, context files | ✅ | docs |
| Built-in extensions: `codemode` (script tool calls), `tool_search`, `mcp` | ✅ | `dist/extensions/{codemode,tool_search,mcp}` |
| Extension/plugin system (tools, commands, shortcuts, providers, events, UI) | ✅ | `docs/extensions.md` |
| SDK + RPC + JSON + print modes | ✅ | `docs/sdk.md`, `docs/rpc.md` |
| Model providers (OpenAI-compatible, Anthropic, Ollama, llama.cpp, custom) | ✅ | `docs/providers.md` |
| Interactive TUI chat, streaming, steering/queue | ✅ | `docs/` |

So **yes**: as a coding/ops agent, the fork is a genuine general agent — it can
inspect files, run commands, edit, search, and work through multi-step tasks in
a chat.

## What our lab layer adds

| Capability | Where |
|---|---|
| Shared multi-user organism chat (append-only, attributed, verified) | `organism.py`, `chat_server.py`, `chat.py` |
| `organism_say / organism_read / organism_who` + `/say /who` | `lab-core` extension |
| Claim pipeline (`lab_claim_submit/list/verify`, `/claim`) | `claims` plugin |
| Engineer personas + grounded replies (`lab_talk`, `/engineer`) | `engineers` plugin |
| Lab status/experiments/observability (`lab_status`, `lab_experiments`, `lab_observe`, `/lab`) | `observability` plugin |
| Plugin manifest + permission allowlist + load/error events | `lab-core` |

---

## What is *missing* for a full general agent

| Gap | Why it matters | Next plugin |
|---|---|---|
| **Web access** (search + fetch/browse) | agent can't read the web/current sources | `web` plugin (fetch_content/search + citations + cached reads) |
| **Memory recall as a tool** | lab memory/KB (`memory.recall`, `kb.query`) is not exposed to the agent — only organism log read | `memory` plugin (`recall`, `remember`, `provenance`) |
| **Planning / long-horizon goals** | Pi handles multi-step turns, but there is no external goal stack, scheduler, budget, or stop rule for autonomous work | `planner` plugin (goal/subtask DAG, budgets, checkpoints) |
| **Subagents / workers** | `team.py` and engineers are reply personas, not spawnable parallel workers | `subagents` plugin (spawn session, collect results, receipts) |
| **Theorem + decomposition tools** | `theorems.consider`, `decompose`, `proof` exist in Python but aren't exposed to the agent | `reasoning` plugin (`decompose`, `theorems_consider`, `verify_formula`) |
| **Approval / sandbox policy for actions** | Pi tools run with OS permissions; our `CapabilityBroker`/`OversightMonitor` aren't enforced on Pi tool calls | `approvals` plugin (`tool_call` hook: confirm destructive, deny list, audit) |
| **Scheduler / background tasks** | no cron/queue for autonomous cycles while nobody is chatting | `scheduler` plugin / daemon |
| **Code interpreter sandbox** | `bash` is unsandboxed; no isolated interpreter/pip profile for untrusted code | `sandbox` plugin (container/subprocess limits) |
| **Credentials / secret handling** | provider keys via env; no vault or per-user scope | secrets plugin |
| **Multimodal (vision/audio)** | Pi accepts images; no speech pipeline for IN-PLACE biosignal | later |
| **Model routing** | one model per session; no cheap→expensive router (reflex → small → large) | `router` plugin using the model portfolio |
| **Verification of agent actions** | claims are receipted; ordinary agent actions are not (only `pi_event` logs) | action-receipt hook |

---

## The 6 plugins that would make it a *full* general agent

1. **`web`** — search + fetch with citations, cache, and a rate budget.
2. **`memory`** — expose `kb.query` / `memory.recall` / `organism` recall as tools
   with provenance (and "remember" write-back with receipts).
3. **`reasoning`** — `decompose` (elementary / neighbours / higher-order),
   `theorems_consider`, `proof_verify` (symbolic), equation solver.
4. **`planner`** — goal stack, task DAG, budget, stop rule, checkpoints.
5. **`subagents`** — spawn isolated worker sessions (roles from the team) and
   collect attributed results.
6. **`approvals`** — `tool_call` guard: confirm/deny destructive or network
   actions, audit every action with a receipt.

Each is a single file in `pi-fork/extensions/lab-core/plugins/` — no core fork.

---

## One-line answer

> **The Pi runtime gives a genuine general coding agent (loop + OS tools +
> sessions + skills + MCP/codemode + plugins); the lab adds the organism chat
> and verification tools; but web, recall memory, planner, subagents, reasoning
> tools, and action approvals still need to be added as plugins to call it a
> full general agent.**
