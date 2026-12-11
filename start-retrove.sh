#!/bin/sh
# Retrove for Linux: run ./start-retrove.sh (or double-click it in your file manager).
cd "$(dirname "$0")"
for py in python3 python; do
  if command -v "$py" >/dev/null 2>&1; then exec "$py" retrove.py "$@"; fi
done
echo "Retrove needs Python 3. Install it with your package manager, for example:"
echo "  sudo apt install python3      (Debian, Ubuntu, Mint)"
echo "  sudo dnf install python3      (Fedora)"
exit 1
