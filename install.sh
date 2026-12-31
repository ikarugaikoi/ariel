#!/bin/bash
# Modified for Ariel in 2026; the original is MiniSkydive (MiG-NJU), Apache-2.0. See NOTICE.
# On a new Mac (Apple silicon): the Python side in .venv, then the app. Nothing is started, nothing else on the Mac is changed.
set -euo pipefail
cd "$(dirname "$0")"
[ "$(uname -m)" = arm64 ] || { echo "Apple silicon only"; exit 1; }
command -v swift >/dev/null || { echo "Swift is missing: xcode-select --install"; exit 1; }
if [ ! -x .venv/bin/python ]; then
  if command -v uv >/dev/null; then uv venv --seed --python 3.12 .venv
  else
    PY=$(for p in python3.14 python3.13 python3.12 python3; do command -v $p >/dev/null && $p -c 'import sys; sys.exit(sys.version_info < (3, 12))' && { echo $p; break; }; done || true)
    [ -n "$PY" ] || { echo "Python 3.12 or later is missing: brew install uv"; exit 1; }
    "$PY" -m venv .venv
  fi
fi
.venv/bin/python -m pip install -q -e .
.venv/bin/python -m pip install -q --no-deps silero-vad  # only its 2 MB model; what it asks for would be 2 GB
.venv/bin/python -c 'from skydive_agent.config import load_config; from skydive_agent.audio.vad import make_vad; print("[OK] voice detection:", make_vad(load_config("config.toml").vad).backend_name)'
bash scripts/build.sh
echo "Open it: open app/build/Ariel.app"
