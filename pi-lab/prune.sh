#!/usr/bin/env bash
# Reproduce the prune from the installed upstream package.
set -euo pipefail
SRC="${1:-/home/seekbrain/.local/share/seekbrain-bci/install/releases/bci.RSGeKIdj/app/node_modules/@earendil-works/pi-coding-agent}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
rm -rf "$HERE/dist" "$HERE/examples" "$HERE/schemas" "$HERE/docs" "$HERE/node_modules"
cp -a "$SRC/dist" "$SRC/examples" "$SRC/schemas" "$SRC/docs" "$SRC/node_modules" "$HERE/"
cp -a "$SRC/LICENSE" "$SRC/UPSTREAM.md" "$SRC/package.json" "$HERE/"
rm -f "$HERE/CHANGELOG.md"
find "$HERE" -name '*.map' -delete
rm -rf "$HERE/dist/bun"
echo "pruned fork rebuilt from $SRC"
