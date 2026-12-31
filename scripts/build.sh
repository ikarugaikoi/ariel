#!/bin/bash
# Builds and signs the app aside; the one in use is replaced only by one that is signed and verified. Nothing is started.
set -eu
cd "$(dirname "$0")/.."
test -f config.toml
export SKYDIVE_LOCAL_PYTHON="$PWD/.venv/bin/python" SKYDIVE_BUNDLE_OUT="$PWD/app/build.staging"
bash app/scripts/bundle.sh
NEW="$SKYDIVE_BUNDLE_OUT/Ariel.app" APP=app/build/Ariel.app OLD=app/build/previous.app
codesign --verify --deep --strict "$NEW"
mkdir -p app/build
if [ ! -d $APP ] && [ -d $OLD ]; then mv $OLD $APP; fi  # an earlier run stopped halfway
rm -rf $OLD
if [ -d $APP ]; then
  # Another signature would mean another program to macOS, and all permissions gone.
  need() { codesign -d -r- "$1" 2>&1 | grep '^designated' || true; }
  if [ "$(need "$NEW")" != "$(need $APP)" ] && [ "${NEW_SIGNATURE:-}" != ok ]; then echo "signed differently from the app in use, not replaced (NEW_SIGNATURE=ok to do it all the same)"; exit 1; fi
  mv $APP $OLD
fi
mv "$NEW" $APP || { mv $OLD $APP; exit 1; }
rm -rf $OLD "$SKYDIVE_BUNDLE_OUT"
echo "==> $PWD/$APP"
