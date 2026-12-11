#!/bin/sh
# Retrove for macOS: double-click this file to start.
cd "$(dirname "$0")"
if command -v python3 >/dev/null 2>&1; then
  exec python3 retrove.py "$@"
fi
echo "Retrove needs Python 3. Opening the download page..."
open "https://www.python.org/downloads/macos/"
read -r -p "Press Enter to close." _
