#!/bin/bash
# Client Studio installer for macOS. Double-click it (first time: right-click > Open).
# Installs only inside your user folder: no administrator password, nothing system-wide.
#   - uv (Astral) to get Python 3.12          -> ~/.client-studio/uv
#   - Python packages (Pillow, edge-tts)       -> .venv in this folder
#   - Node.js 24 LTS (nodejs.org)              -> ~/.client-studio/node
#   - video engine packages + render browser   -> engine/node_modules
# Every download is checked against its published SHA-256 checksum. It asks before downloading.
# Safe to run again (after an update, or to repair): it skips what is already there.
#   ./Install\ Client\ Studio.command --yes    answers "yes" to every question (used by the automated test)
set -euo pipefail
cd "$(dirname "$0")"
STUDIO="$(pwd)"
TOOLS="$HOME/.client-studio"
UV_VERSION="0.13.13"
NODE_VERSION="v24.24.0"
YES=0; [ "${1:-}" = "--yes" ] && YES=1

say()  { printf '\n\033[1m%s\033[0m\n' "$*"; }
ask()  { [ "$YES" = 1 ] && return 0; read -r -p "$1 [y/N] " a; [[ "$a" =~ ^[Yy] ]]; }
fail() { printf '\n\033[31mStopped: %s\033[0m\n' "$*"; [ "$YES" = 1 ] || read -r -p "Press Return to close."; exit 1; }
verify() {  # verify <file> <expected sha256>
  local got; got="$(shasum -a 256 "$1" | awk '{print $1}')"
  [ "$got" = "$2" ] || fail "checksum mismatch for $(basename "$1") (download damaged or tampered). Nothing was installed."
}

[ "$(uname -s)" = "Darwin" ] || fail "this installer is for macOS."
case "$(uname -m)" in
  arm64)  UV_ARCH="aarch64-apple-darwin"; NODE_ARCH="darwin-arm64" ;;
  x86_64) UV_ARCH="x86_64-apple-darwin";  NODE_ARCH="darwin-x64" ;;
  *) fail "unsupported Mac processor: $(uname -m)" ;;
esac
mkdir -p "$TOOLS"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT

say "Client Studio setup"
echo "Code folder:  $STUDIO"
echo "Tools folder: $TOOLS"
echo "Your content will live in: $HOME/ClientStudio (never changed by this installer)"

# 1. uv ---------------------------------------------------------------------------------------------
UV="$TOOLS/uv/uv"
if [ -x "$UV" ] && "$UV" --version | grep -q "$UV_VERSION"; then
  echo "✓ uv $UV_VERSION already installed"
else
  say "Step 1 of 4: uv $UV_VERSION (Python installer by Astral, about 20 MB, from github.com/astral-sh/uv)"
  ask "Download and install it?" || fail "uv is needed to install Python."
  base="https://github.com/astral-sh/uv/releases/download/$UV_VERSION/uv-$UV_ARCH.tar.gz"
  curl -fsSL "$base" -o "$TMP/uv.tar.gz" || fail "download failed: $base"
  curl -fsSL "$base.sha256" -o "$TMP/uv.sha256" || fail "download failed: $base.sha256"
  verify "$TMP/uv.tar.gz" "$(awk '{print $1}' "$TMP/uv.sha256")"
  rm -rf "$TOOLS/uv"; mkdir -p "$TOOLS/uv"
  tar -xzf "$TMP/uv.tar.gz" -C "$TOOLS/uv" --strip-components 1
  echo "✓ uv installed"
fi

# 2. Python 3.12 + packages ------------------------------------------------------------------------
if [ -x .venv/bin/python ] && .venv/bin/python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)"; then
  echo "✓ Python $(.venv/bin/python -c 'import platform; print(platform.python_version())') already set up"
else
  say "Step 2 of 4: Python 3.12 (about 40 MB, from python-build-standalone via uv)"
  ask "Download and install it?" || fail "Python is needed."
  UV_PYTHON_INSTALL_DIR="$TOOLS/python" "$UV" venv --python 3.12 .venv || fail "could not create the Python environment."
fi
echo "Installing Python packages (Pillow, edge-tts)…"
UV_PYTHON_INSTALL_DIR="$TOOLS/python" "$UV" pip install --python .venv/bin/python -r requirements.txt --quiet \
  || fail "could not install the Python packages."
echo "✓ Python packages ready"

# 3. Node.js -----------------------------------------------------------------------------------------
NODE="$TOOLS/node/bin/node"
if [ -x "$NODE" ] && [ "$("$NODE" --version)" = "$NODE_VERSION" ]; then
  echo "✓ Node.js $NODE_VERSION already installed"
else
  say "Step 3 of 4: Node.js $NODE_VERSION (about 50 MB, from nodejs.org)"
  ask "Download and install it?" || fail "Node.js is needed for the video engine."
  file="node-$NODE_VERSION-$NODE_ARCH.tar.gz"
  curl -fsSL "https://nodejs.org/dist/$NODE_VERSION/$file" -o "$TMP/$file" || fail "download failed: $file"
  curl -fsSL "https://nodejs.org/dist/$NODE_VERSION/SHASUMS256.txt" -o "$TMP/SHASUMS256.txt" || fail "download failed: SHASUMS256.txt"
  verify "$TMP/$file" "$(grep " $file\$" "$TMP/SHASUMS256.txt" | awk '{print $1}')"
  rm -rf "$TOOLS/node"; mkdir -p "$TOOLS/node"
  tar -xzf "$TMP/$file" -C "$TOOLS/node" --strip-components 1
  echo "✓ Node.js installed"
fi
export PATH="$TOOLS/node/bin:$PATH"

# 4. Video engine ------------------------------------------------------------------------------------
LOCK_HASH="$(shasum -a 256 engine/package-lock.json | awk '{print $1}')"
MARK="engine/node_modules/.cs-lock-hash"
if [ -f "$MARK" ] && [ "$(cat "$MARK")" = "$LOCK_HASH" ]; then
  echo "✓ Video engine packages up to date"
else
  say "Step 4 of 4: video engine packages (Remotion, about 300 MB, from npmjs.com) and the render browser (about 90 MB)"
  ask "Download and install them?" || fail "the video engine packages are needed to make videos."
  (cd engine && npm ci --no-audit --no-fund) || fail "npm ci failed."
  (cd engine && npx remotion browser ensure) || fail "could not download the render browser."
  echo "$LOCK_HASH" > "$MARK"
  echo "✓ Video engine ready"
fi

mkdir -p "$HOME/ClientStudio"
chmod +x "Start Client Studio.command" 2>/dev/null || true

say "Done."
echo "Start the dashboard: double-click “Start Client Studio.command”."
echo "The AI agent (Claude Code, Codex or Gemini) is installed separately: see Setup & help in the dashboard."
if [ "$YES" = 0 ] && ask "Start Client Studio now?"; then
  exec "./Start Client Studio.command"
fi
