# Asset policy for the pi-fork

"Strip everything that isn't an asset" — the fork keeps only what makes the
agent *work* or makes it *usable/auditable*, and drops the rest.

## Kept (assets)

| Path | Why it is an asset |
|---|---|
| `dist/` | the runtime: CLI, agent loop, tools, TUI, extension loader, modes |
| `node_modules/` | fork-local runtime deps (`typebox`, `undici`) |
| `examples/` | reference implementations for tools, SDK, extensions |
| `docs/` | operational + API contract reference |
| `schemas/` | machine-readable config/tool schemas |
| `LICENSE`, `UPSTREAM.md` | provenance and legal |
| `package.json` | manifest (`pi-lab-fork`, bin `pi-lab`) |
| `extensions/lab-bridge/` | the wiring: observability + engineer chat |

## Removed (non-assets)

| Path | Reason |
|---|---|
| `CHANGELOG.md` (~624 KB) | historical prose, not runtime or reference |
| `**/*.map` (source maps) | debugging artifacts, not needed to run |
| `dist/bun/` | alternate Bun-only entry path, unused under Node |
| `dist/bun` / duplicate binary assets | dead weight for this fork |

## Runtime dependency note

The pruned package still imports sibling packages (`@earendil-works/pi-ai`,
`pi-agent-core`, `pi-tui`, `pi-codemode`, `pi-mcp`, `pi-telemetry`) that live
in the upstream app's `node_modules`. `run.sh` resolves them via `NODE_PATH`
instead of copying ~650 MB of transitive deps into the fork. Set
`UPSTREAM_NODE_MODULES` to override the path.

## Reproduce

```bash
./prune.sh [path-to-upstream-pi-coding-agent]
```
