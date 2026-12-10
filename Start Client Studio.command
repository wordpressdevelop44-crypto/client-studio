#!/bin/bash
# macOS launcher: double-click to start Client Studio, then the dashboard opens in the browser.
# First time only: right-click this file > Open (macOS asks because it was downloaded).
# Close this Terminal window to stop the dashboard.
cd "$(dirname "$0")" || exit 1
TOOLS="$HOME/.client-studio"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH" # where AI agent CLIs usually live
[ -d "$TOOLS/node/bin" ] && export PATH="$TOOLS/node/bin:$PATH"     # Node.js from the installer comes first

if [ -x .venv/bin/python ]; then
  PY=".venv/bin/python"                                              # Python from the installer
else
  PY="$(command -v python3 || true)"
fi
if [ -z "$PY" ]; then
  echo "Client Studio is not set up yet. Double-click “Install Client Studio.command” first."
  read -r -p "Press Return to close."
  exit 1
fi
if curl -fs -o /dev/null "http://127.0.0.1:3838/api/videos"; then
  echo "Client Studio is already running. Opening it…"
  open "http://127.0.0.1:3838"
  exit 0
fi
caffeinate -i -w $$ &                                                # keep the Mac awake while it runs (renders take minutes)
( sleep 2; open "http://127.0.0.1:3838" ) &
exec "$PY" server.py
