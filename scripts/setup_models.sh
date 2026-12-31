#!/bin/bash
# The second speech model (Qwen3-ASR, 2.5 GB, Apple silicon only): it rewrites a finished sentence more exactly than the
# quick one. Optional: without it Ariel uses the quick one alone. The thinking model is set up apart (docs/models.md).
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PYTHON:-.venv/bin/python}"  # the one install.sh has found or fetched
[ -x asr-venv/bin/python ] || "$PY" -m venv asr-venv
asr-venv/bin/python -m pip install -q "mlx-audio==0.6.10" huggingface_hub
asr-venv/bin/python - <<'PY'
from huggingface_hub import snapshot_download
print(snapshot_download("mlx-community/Qwen3-ASR-1.7B-8bit", revision="a8379a2e2f9e313c9292cdf1af4055ab56d50d55", local_dir="models/Qwen3-ASR-1.7B-8bit"))
PY
echo "done; restart Ariel"
