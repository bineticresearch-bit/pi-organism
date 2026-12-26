# pi-lab-fork

Pruned fork of the SeekBrain/Pi coding agent, wired into the autonomous lab:
**observability + the ability to talk to each engineer and view results.**

- Runtime: `dist/` (copied from installed `@earendil-works/pi-coding-agent`)
- Wiring: `extensions/lab-core/index.js`
- Assets kept/pruned: see `ASSETS.md`
- Reproduce the prune: `./prune.sh`

## Run

```bash
cd pi-fork
./run.sh                                    # interactive pi-lab with lab-bridge loaded
./run.sh --list-models --offline            # sanity check
./run.sh --extension ./extensions/lab-core/index.js --mode print "lab status"
```

`run.sh` sets `NODE_PATH` to the upstream app's `node_modules` (for sibling
`@earendil-works/*` packages) and always loads `extensions/lab-bridge`.
Override paths with `UPSTREAM_NODE_MODULES`, `LAB_DIR`, `LAB_ROOT`.

## What the lab-core extension adds (chat-first + plugins)

`lab-core` joins the shared organism (multi-user chat log) and loads plugins
from `extensions/lab-core/plugins/*.js`. See `../lab/ORGANISM.md`.

### Core tools
`organism_say`, `organism_read`, `organism_who`, `lab_plugins`

### Core commands
`/say <text>`, `/who`, `/plugins`

### Plugins (drop a file in `plugins/`, no core change)

| Plugin | Tools | Commands |
|---|---|---|
| `claims` | `lab_claim_submit`, `lab_claim_list`, `lab_claim_verify` | `/claim` |
| `engineers` | `lab_engineers`, `lab_talk` | `/engineer` |
| `observability` | `lab_status`, `lab_experiments`, `lab_observe` | `/lab` |

### Lifecycle observability
`session_start`, `tool_call`, `agent_end`, `session_shutdown`, `plugin_loaded`
append attributed events to `../lab_workspace/organism/events.jsonl`.

## Engineers

| Name | Role | Answers from |
|---|---|---|
| Ada | Director | lab report, team backlog, open hypotheses |
| Bram | Architect | hypotheses, blackboard proposals |
| Cy | Engineer | experiments, weight ledger |
| Dee | Safety | red-team probes, alerts, kill switch |
| Eli | QA | eval suite score, promotion gate |
| Fay | Chronicler | receipts, ledger verify, checkpoints |

The bridge shells out to `../lab/engineer_chat.py` and
`../lab/observability_hub.py`; both are stdlib Python and work offline.

## Dashboard

```bash
cd ../lab
python3 observability_hub.py --serve --port 8765   # http://127.0.0.1:8765/
python3 observability_hub.py --snapshot            # JSON one-shot
```

## Verified

- `node --check extensions/lab-core/index.js` → OK
- `./run.sh --mode json -p "hi" --offline` → extension loaded; wrote
  `session_start` + `session_shutdown` into `lab_workspace/organism/events.jsonl` (kind `pi_event`)
- `lab/engineer_chat.py --talk Ada|Dee|Eli ...` → grounded replies from real lab state
- `lab/observability_hub.py --serve` → `GET /` 200, `GET /api/snapshot` 200
