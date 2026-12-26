#!/usr/bin/env bash
set -euo pipefail
PREFIX="${PI_ORGANISM_HOME:-$HOME/.pi-organism}"
BIN_DIR="${PI_ORGANISM_BIN:-$HOME/.local/bin}"
rm -rf "$PREFIX"
rm -f "$BIN_DIR/pi-organism" "$BIN_DIR/pi-lab" "$BIN_DIR/pi-lab-console" "$BIN_DIR/pi-lab-chat"
echo "Removed Pi Organism from $PREFIX"
