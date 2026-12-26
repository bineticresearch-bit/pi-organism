# Source provenance

This package starts from the published `@earendil-works/pi-coding-agent` 1.2.0 distribution included in the SeekBrain BCI Linux x64 baseline. The upstream project is [Pi](https://github.com/earendil-works/pi), and the corresponding tag is `v1.2.0`. The upstream MIT notice is in [LICENSE](LICENSE).

The initial copy preserves the compiled SDK, CLI, and assets. Its package metadata identifies the SeekBrain build. The SeekBrain CLI and Web use the upstream import name as a compatibility alias for this local package. To develop the agent in TypeScript, start from the corresponding upstream source and build this package with the same public exports and runtime paths.

BCI changes the default system preamble in `dist/core/system-prompt.js` to identify the assistant as SeekBrain Coding Agent.
