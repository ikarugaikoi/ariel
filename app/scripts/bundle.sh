#!/bin/bash
# Modified for Ariel in 2026; the original is MiniSkydive (MiG-NJU), Apache-2.0. See NOTICE.
# Builds Ariel.app into app/build (or $SKYDIVE_BUNDLE_OUT) and writes down in it which folder it belongs to: this one, or $SKYDIVE_ROOT.
set -eu
cd "$(dirname "$0")/.."
ROOT="${SKYDIVE_ROOT:-$(cd .. && pwd)}"
PYTHON="${SKYDIVE_LOCAL_PYTHON:-$ROOT/.venv/bin/python}"
OUT="${SKYDIVE_BUNDLE_OUT:-build}"
SIGN_ID="${SKYDIVE_SIGN_ID:-}"
# With an identity of its own macOS keeps the permissions across rebuilds; signed ad hoc, every build has to be allowed anew.
if [ -z "$SIGN_ID" ] && security find-identity -p codesigning 2>/dev/null | grep -q '"Skydive-Agent Dev"'; then  # without -v: one made at home is not "valid", and signs all the same
  SIGN_ID="Skydive-Agent Dev"
fi
test -x "$PYTHON" || { echo "no Python at $PYTHON: run install.sh first" >&2; exit 1; }

swift build --disable-sandbox -c release --product MiniSkydiveApp
BIN="$(swift build --disable-sandbox -c release --show-bin-path)"

APP="$OUT/Ariel.app"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$BIN/MiniSkydiveApp" "$APP/Contents/MacOS/Ariel"
cp Resources/MiniSkydive-Info.plist "$APP/Contents/Info.plist"
cp -R Resources/*.lproj Resources/AppIcon.icns Resources/Assets.car Resources/BrandMark.png "$APP/Contents/Resources/"  # Assets.car: assets/Ariel.icon by actool
printf 'APPL????' > "$APP/Contents/PkgInfo"
"$PYTHON" -B -c 'import json, sys; json.dump({"python": sys.argv[1], "root": sys.argv[2]}, open(sys.argv[3], "w"))' "$PYTHON" "$ROOT" "$APP/Contents/Resources/local-brain.json"

codesign --force --options runtime --timestamp=none --entitlements Resources/MiniSkydive.entitlements --sign "${SIGN_ID:--}" "$APP"
codesign --verify --strict "$APP"
plutil -lint "$APP/Contents/Info.plist" >/dev/null
echo "==> $APP, for $ROOT"
