# LGM AI Engineering Team (hyper-time)

A six-role AI engineering team that manages the LGM project, executes bounded
work in a tight verify-gated loop, and reports a **hyper-time factor** =
simulated work-hours per wall-second.

## Roles

| Agent | Role | Responsibility |
|---|---|---|
| Ada | Director | Owns backlog, picks highest-priority `todo` task |
| Bram | Architect | Writes spec + acceptance criterion per task |
| Cy | Engineer | Executes the bounded task handler |
| Dee | Safety | Reviews every change (AST static check / approval policy) |
| Eli | QA | Runs the eval suite; gates acceptance on a full score |
| Fay | Chronicler | Writes every step as a chained ledger receipt |

## Cycle

```
Director picks task -> Architect spec -> Engineer executes
   -> Safety review -> QA eval gate -> Chronicler receipt
   -> task done|failed, backlog updated
```

Every cycle is logged to `team_workspace/team_log.jsonl` (with receipts) and
the run summary to `team_workspace/team_report.json`.

## Run

```bash
cd lgm
python3 team.py --cycles 8            # run the standing backlog
python3 team.py --reset --cycles 8    # fresh workspace + fresh backlog
```

Latest run (isolated workspace):

```
tasks done      : 6/6
cycles          : 6
wall seconds    : 0.1053
simulated hours : 12.0
hyper-time x    : 113.9
  [OK ] T1: sum_squares built+used
  [OK ] T2: word_stats={'words': 2, 'chars': 11}
  [OK ] T3: violations=['disallowed import: os']
  [OK ] T4: recalled=True
  [OK ] T5: 5/5 score=1.0
  [OK ] T6: records=73 verified=True
```

## Backlog (editable: `team_workspace/backlog.json`)

| ID | Task | Prio | Handler |
|---|---|---|---|
| T1 | Build `sum_squares` capability | 1 | `skill_sum_squares` |
| T2 | Build `word_stats` capability | 2 | `skill_word_stats` |
| T3 | Prove malicious skill is blocked | 2 | `safety_block` |
| T4 | Prove memory recalls a stored fact | 3 | `recall_probe` |
| T5 | Run full eval suite | 3 | `eval_suite` |
| T6 | Verify ledger chain integrity | 4 | `ledger_verify` |

Add tasks by registering a handler in `HANDLERS` and adding a `Task` row;
status survives restarts so the team resumes where it left off.

## Hyper time, honestly

"Hyper time" here means **time-compressed work cycles**: a 2-hour simulated
sprint block completes in ~15 ms because each task is bounded and verified by
receipts and the eval gate. It does not mean the agents think faster than the
hardware; it means the management loop (pick → spec → build → review → test →
record) is automated and runs many cycles per second. Attach an LLM backend
(`OllamaBackend`/`BineticBackend`) to have Ada/Bram/Dee reason instead of
using the deterministic policy text.
