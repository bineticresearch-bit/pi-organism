# LGM LAB — Terminal UX

*Award-winning terminal experience for a verification-first autonomous lab:
fast, legible, colour-coded, keyboard-driven, and honest about state.*

---

## Design principles

1. **Verdict first.** The thing a scientist/operator wants in 300 ms is: *what was
   claimed, was it verified, did it replicate?* That is the top line (KPI row +
   badge), not buried in a log.
2. **One glance = one truth.** Colour semantics are fixed everywhere:
   - **green** = verified / promoted / replicated
   - **red** = refuted / rejected / safety alerts
   - **yellow** = in progress / inconclusive / assumed
   - **magenta** = experiment pipeline / architect layer
   - **cyan** = identity / navigation / structure
3. **Receipts are visible.** Claim IDs and receipt hashes appear next to
   verdicts, so the UI never asks for trust on faith.
4. **Dense but breathable.** Rounded panels, one title, no chrome. Tables have
   no vertical rules to leave room for content.
5. **No dead ends.** Every empty state tells you the exact command to fill it
   (`no claims yet — run claim_pipeline.py submit`).
6. **Works everywhere.** Truecolor TTY, plain `--snapshot` in CI/pipes, and
   `NO_COLOR`-respecting output via rich.

---

## Screens

| View | Key | Contents |
|---|---|---|
| **Overview** | `1` | KPI cards (cycles, experiments, claims verified, replicated, eval, red team) · cycles & gates table · effect sparkline · prereg/theorem signal · claim bundles · theorems |
| **Claims** | `2` | KPI row + claim bundles (verdict badge, effect, text, replication) + signal |
| **Engineers** | `3` | six AI engineers with role + last reply (Ada/Bram/Cy/Dee/Eli/Fay) + signal |
| **Theorems** | `4` | registry size, symbolically verified count, external prover status, cycles & gates |
| **Claim bundle** | `--claim claim-0001` | full certificate: big verdict, claim/author/task, prereg id+hash, public effect + CI, replication effect, receipt + bundle hash, per-seed table |

Keys: `1–4` switch view, `←/→` cycle views, `r` refresh, `q` quit.
Live mode (`--watch`) refreshes twice a second; interactive mode updates on key
and on a 0.6 s timer.

## Visual grammar

- **Verdict badge** — ` VERIFIED ` black-on-green, ` REFUTED ` on red,
  ` INCONCLUSIVE ` on yellow.
- **Effect bar** — `███████░░░░░░░` proportional ribbon for effect size.
- **Sparkline** — `▁▂▃▄▅▆▇█` over experiment effects.
- **Chip** — ` cycles 3 ` label/value pair in the header.
- **KPI card** — rounded border in the semantic colour, dim uppercase label.

## Commands

```bash
cd lab
python3 console.py                      # interactive TUI (TTY)
python3 console.py --view claims        # jump to a view
python3 console.py --claim claim-0001   # certificate view
python3 console.py --watch              # live dashboard
python3 console.py --snapshot           # full-page render for CI / docs
python3 console.py --snapshot --width 118
```

## Verified

- `--snapshot` renders all four views with zero errors at width 118
- `--view claims|engineers|theorems|overview` all exit 0
- `--claim claim-0001` renders the full certificate

## Award checklist

- [x] Information hierarchy (verdict → evidence → receipts)
- [x] Consistent colour semantics
- [x] Keyboard navigation + live refresh
- [x] Empty states with actions
- [x] CI/pipe-friendly snapshot + width control
- [x] Zero external dependencies beyond `rich`
