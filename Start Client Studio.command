#!/bin/bash
# macOS launcher: double-click to start Client Studio, then the dashboard opens in the browser.
# First time only: right-click this file > Open (macOS asks because it was downloaded).
cd "$(dirname "$0")" || exit 1
PY="$(command -v python3 || true)"
if [ -z "$PY" ]; then
  echo "Python 3 is not installed. Please run the setup first (see README)."
  read -r -p "Press Return to close."
  exit 1
fi
( sleep 2; open "http://127.0.0.1:3838" ) &
exec "$PY" server.py
