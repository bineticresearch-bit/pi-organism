# The Organism — chat-first, multi-user, plugin-extensible

*How the lab stays one evolving mind even when many users and sessions connect.*

---

## 0. The principle

**The organism is the state; users are temporary senses and hands.**

- **One shared, append-only event log** (`lab_workspace/organism/events.jsonl`):
  every chat message, engineer reply, claim result, membership, plugin load and
  pi lifecycle event is an ordered, hash-chained record with an `actor`, `seq`,
  `prev` and `final`.
- **Many users, one mind:** anyone can join; each event is attributed; the
  history is the same for everyone; the state evolves globally. No merge
  conflicts — appends take an exclusive `flock` and the chain is recomputable.
- **Sessions are ephemeral, the organism persists:** a pi session, a chat
  client, a plugin call — all are just ways to read/write the same log.
- **Plugins extend the organism, not fork it:** every plugin call that matters
  appends an attributed event, so new capabilities are visible to everyone.

---

## 1. The chat experience (main surface)

```
python3 chat_server.py --port 8787      # one shared organism
python3 chat.py --name alice            # user 1
python3 chat.py --name bob              # user 2 — same room, same history
```

Inside chat:

| Input | Effect |
|---|---|
| `hello` | organism mind replies (LLM backend if attached, else reflex) |
| `/status` | organism state (seq, members, event counts, verified) |
| `/who` | members present |
| `/claim <text>` | submits to the claim pipeline → pre-register → sealed eval → replicate → signed bundle |
| `/claim list` / `/claim verify <id>` | browse / re-verify bundles |
| `@Ada <question>` | replies as that engineer (Ada/Bram/Cy/Dee/Eli/Fay), grounded in lab state |
| `/help` | commands |

Every line is a coloured, timestamped, attributed chat event. Structured events
(`claim_result`, `engineer_reply`, `member_join`, `pi_event`) are kept in the
log for audit and observability — the chat renders only the `chat` lines to
avoid double display.

CLI helpers for scripts/CI: `--once "<text>"` and `--local` (in-process, no
server).

---

## 2. Pi integration — chat is still Pi

The pruned fork loads `extensions/lab-core/index.js`, which:

- **joins the organism** (actor = `PI_LAB_USER` / `$USER`)
- exposes core tools `organism_say`, `organism_read`, `organism_who`, `lab_plugins`
- exposes commands `/say`, `/who`, `/plugins`
- logs `session_start`, `tool_call`, `agent_end`, `session_shutdown`,
  `plugin_loaded` as organism events
- **loads plugins** from `extensions/lab-core/plugins/*.js`

So the Pi TUI itself is a chat client of the organism: a user can talk to Pi,
and Pi can talk into the shared room / submit claims / ask engineers — while
other users are doing the same in other sessions.

---

## 3. Plugin architecture

A plugin is a single ESM file in `pi-fork/extensions/lab-core/plugins/`:

```js
export const manifest = {
  name: "claims",
  version: "1.0.0",
  description: "submit, list and verify claim bundles",
  permissions: ["organism", "lab-read", "lab-write"],
};

export default function (pi, host) {
  pi.registerTool({ /* name, label, description, parameters, execute */ });
  pi.registerCommand("claim", { description: "…", handler: async (args, ctx) => {} });
}
```

`host` provides: `py(script, args)` (python bridge), `jsonOr`, `textResult`,
`Type` (TypeBox), `LAB_DIR`, `ROOT`, `ACTOR`, `logEvent(kind, payload)`,
`registerPluginInfo`.

**Safety:** manifests must declare a name and only permissions from
`{organism, lab-read, lab-write, observability}`; invalid manifests are rejected
and logged (`plugin_rejected`), load failures are logged (`plugin_error`) and
never crash the host.

Current plugins (tested via a mock Pi host):

| Plugin | Tools | Commands |
|---|---|---|
| `claims` | `lab_claim_submit`, `lab_claim_list`, `lab_claim_verify` | `/claim` |
| `engineers` | `lab_engineers`, `lab_talk` | `/engineer` |
| `observability` | `lab_status`, `lab_experiments`, `lab_observe` | `/lab` |

Add a plugin by dropping a file in `plugins/` — no core changes, no fork of the
organism.

---

## 4. Why this scales as one organism

- **Append-only + flock** → concurrent users/sessions/plugins cannot corrupt
  state; every write is ordered and receipted.
- **Attribution everywhere** → per-user contributions are separable (who said,
  who submitted, which plugin acted) without splitting the mind.
- **Replay/verify** → `organism.py --verify` checks the whole chain; any user
  can audit.
- **Chat as protocol** → humans, Pi agents and plugins all speak the same
  message bus; the chat is the UI and the API at once.
- **Plugins as capabilities** → extension surface for drafters, decision
  models, classifiers, tools — each added as a plugin, each event recorded.

---

## 5. Verified

- Two users (alice, bob) against one server: shared history, `/who` shows both,
  `/status` reports `verified: true`, `@Ada` replies, `/claim` yields
  `claim-0001 VERIFIED`.
- Pi fork loads `lab-core` + 3 plugins: organism log shows `plugin_loaded` for
  claims, engineers, observability, plus `session_start` / `session_shutdown`.
- Mock Pi host: 12 tools + 6 commands registered; python-backed tools returned
  live lab state (cycles 3, experiments 2, claims 2, red team 5/5).
