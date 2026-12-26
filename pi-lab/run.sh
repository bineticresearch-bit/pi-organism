#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
export LAB_DIR="${LAB_DIR:-$ROOT/lab}"
export LAB_ROOT="${LAB_ROOT:-$LAB_DIR/lab_workspace}"
if [[ -n "${UPSTREAM_NODE_MODULES:-}" ]]; then
  export NODE_PATH="${UPSTREAM_NODE_MODULES}${NODE_PATH:+:$NODE_PATH}"
elif [[ -n "${NODE_PATH:-}" ]]; then
  export NODE_PATH
fi
exec node "$HERE/dist/bundle/cli.js" -e "$HERE/extensions/lab-core/index.js" "$@"
