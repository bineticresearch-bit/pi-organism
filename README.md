# Pi Organism

A chat-first, plugin-extensible Pi coding agent wired to the autonomous AI lab.

## Install

Requirements: Linux/macOS, Node.js 22.19+, and Python 3.

```bash
unzip pi-organism.zip
cd pi-organism
bash install.sh
pi-organism
```

Custom location:

```bash
./install.sh --prefix /opt/pi-organism --bin-dir ~/.local/bin
```

If `~/.local/bin` is not on your `PATH`, the installer prints the exact line to add.

## Commands

- `pi-organism` (or `pi-lab`) — main chat-first Pi experience
- `pi-lab-console --snapshot` — lab dashboard snapshot
- `pi-lab-chat --local --name alice` — shared organism chat

Inside Pi:

- `/plugins` — installed capabilities
- `/who` — organism members
- `/say <message>` — shared chat
- `/claim <claim>` — run the claim workflow
- `/engineer <name> <question>` — talk to an engineer
- `/lab` — observability summary
- `/provider-add` — interactively add an OpenAI-, Anthropic-, or Google-compatible provider
- `/providers` — list custom providers

The `/model` selector also contains **＋ Add custom provider…**. The setup wizard writes a private `models.json`, refreshes the model runtime, and supports Ollama, LM Studio, vLLM, SGLang, OpenAI-compatible gateways, Anthropic-compatible endpoints, and Google-compatible endpoints. Prefer environment-variable authentication; secrets are never written to the repository.

## Included

- Pruned Pi runtime and TUI
- Chat-first shared organism
- Plugin host and plugins for claims, engineers, observability, memory, reasoning, planning, subagents, approvals, web, and infrastructure evolution
- Autonomous lab, theorem/proof registry, benchmark and claim pipeline
- Local general-mind foundation and engineering team

Runtime state is created in `~/.pi-organism/lab/lab_workspace`. API keys and model credentials are not bundled.

## Verify tool wiring

The bundled smoke test loads the real extension host in an isolated workspace and exercises every safe/local tool while validating the Pi tool-result contract:

```bash
LAB_DIR="$HOME/.pi-organism/lab" \
  node "$HOME/.pi-organism/pi-lab/extensions/lab-core/smoke-test.js"
```

State-changing tools are guarded by the approval plugin. Interactive sessions ask for confirmation; non-interactive runs deny guarded actions unless `LAB_APPROVE=1` is explicitly set. Dry-run infrastructure evolution remains safe by default.

## Models and credentials

Configure a Pi-supported provider or local Ollama installation after launch. Binetic integration is optional and uses `BINETIC_API_KEY`. Never place credentials in the installation archive.

## License and provenance

The Pi fork derives from `@earendil-works/pi-coding-agent` under MIT. See `pi-lab/LICENSE` and `pi-lab/UPSTREAM.md`.
