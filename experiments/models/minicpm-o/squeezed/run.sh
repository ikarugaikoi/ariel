#!/bin/zsh
# run.sh ears|eyes <cases.json> <folder with the clips or pictures> <out.jsonl>       with O55_VISION=helped also text recognition and rendered text
# Expects next to this folder: engine/ and engine-local/ (built), models/, venv/, home/ (empty). The queue for the graphics chip is left out here.
set -eu
dir=${0:A:h}
export PYTHONDONTWRITEBYTECODE=1
export TMPDIR="$dir/../home"
exec "$dir/../venv/bin/python" "$dir/main.py" "$@"
