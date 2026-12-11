#!/bin/sh
# Build Retrove.app on this Mac, keeping the venv, caches and output out of the
# project folder. Usage: packaging/build-mac.sh [output folder]
set -e
cd "$(dirname "$0")/.."
OUT="${1:-${RETROVE_BUILD_DIR:-build}}"
mkdir -p "$OUT"
if [ ! -x "$OUT/venv/bin/pyinstaller" ]; then
  python3 -m venv "$OUT/venv"
  PIP_CACHE_DIR="$OUT/pip-cache" "$OUT/venv/bin/pip" install -q pyinstaller certifi
fi
[ -x "$OUT/venv/bin/dmgbuild" ] || PIP_CACHE_DIR="$OUT/pip-cache" "$OUT/venv/bin/pip" install -q dmgbuild
export PYINSTALLER_CONFIG_DIR="$OUT/pyi-config"
"$OUT/venv/bin/pyinstaller" --noconfirm --clean \
  --workpath "$OUT/work" --distpath "$OUT/dist" packaging/retrove.spec
rm -rf "$OUT/dist/Retrove"            # the loose folder; the .app has everything
[ "$(uname -m)" = arm64 ] && KIND=AppleSilicon || KIND=Intel
ZIP="Retrove-macOS-$KIND.zip"
( cd "$OUT/dist" && rm -f "$ZIP" && ditto -c -k --keepParent Retrove.app "$ZIP" )
# the disk image with the drag-to-Applications window (packaging/dmg/)
DMG="Retrove-macOS-$KIND.dmg"
rm -f "$OUT/dist/$DMG"
"$OUT/venv/bin/dmgbuild" -s packaging/dmg/settings.py -D app="$OUT/dist/Retrove.app" \
  -D dir=packaging/dmg "Retrove" "$OUT/dist/$DMG"
echo "Built: $OUT/dist/Retrove.app, $OUT/dist/$ZIP and $OUT/dist/$DMG"
