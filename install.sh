#!/usr/bin/env bash
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PREFIX="${PI_ORGANISM_HOME:-$HOME/.pi-organism}"
BIN_DIR="${PI_ORGANISM_BIN:-$HOME/.local/bin}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --prefix) PREFIX="${2:?missing value for --prefix}"; shift 2 ;;
    --bin-dir) BIN_DIR="${2:?missing value for --bin-dir}"; shift 2 ;;
    -h|--help)
      echo "Usage: ./install.sh [--prefix DIR] [--bin-dir DIR]"
      exit 0 ;;
    *) echo "Unknown option: $1" >&2; exit 2 ;;
  esac
done

command -v node >/dev/null || { echo "Node.js 22.19+ is required." >&2; exit 1; }
command -v python3 >/dev/null || { echo "Python 3 is required." >&2; exit 1; }
node -e 'const [a,b]=process.versions.node.split(".").map(Number); if(a<22 || (a===22 && b<19)) process.exit(1)' || {
  echo "Node.js 22.19+ is required; found $(node --version)." >&2; exit 1;
}

mkdir -p "$PREFIX" "$BIN_DIR"
for part in pi-lab lab lgm; do
  rm -rf "$PREFIX/$part"
  cp -a "$HERE/$part" "$PREFIX/$part"
done
# Some ZIP extractors do not preserve Unix execute bits.
chmod +x "$PREFIX/pi-lab/run.sh"

cat > "$BIN_DIR/pi-organism" <<EOF
#!/usr/bin/env bash
set -euo pipefail
export LAB_DIR="\${LAB_DIR:-$PREFIX/lab}"
export LAB_ROOT="\${LAB_ROOT:-\$LAB_DIR/lab_workspace}"
exec "$PREFIX/pi-lab/run.sh" "\$@"
EOF
chmod +x "$BIN_DIR/pi-organism"
ln -sf "$BIN_DIR/pi-organism" "$BIN_DIR/pi-lab"

cat > "$BIN_DIR/pi-lab-console" <<EOF
#!/usr/bin/env bash
set -euo pipefail
export LAB_ROOT="\${LAB_ROOT:-$PREFIX/lab/lab_workspace}"
exec python3 "$PREFIX/lab/console.py" "\$@"
EOF
chmod +x "$BIN_DIR/pi-lab-console"

cat > "$BIN_DIR/pi-lab-chat" <<EOF
#!/usr/bin/env bash
set -euo pipefail
export LAB_ROOT="\${LAB_ROOT:-$PREFIX/lab/lab_workspace}"
exec python3 "$PREFIX/lab/chat.py" "\$@"
EOF
chmod +x "$BIN_DIR/pi-lab-chat"

if [[ ":$PATH:" != *":$BIN_DIR:"* ]]; then
  echo "Add this to your shell profile: export PATH=\"$BIN_DIR:\$PATH\""
fi

echo "Installed Pi Organism to $PREFIX"
echo "Launch: pi-organism"
echo "Lab console: pi-lab-console --snapshot"
echo "Shared chat: pi-lab-chat --local --name \$USER"
