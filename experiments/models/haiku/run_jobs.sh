#!/bin/bash
# run_jobs.sh <seed> [model]: the everyday jobs with Claude. Needs the source of 29 December (see ../old-tools), ANTHROPIC_API_KEY, and pip install anthropic. Costs a few cents.
# ARIEL=<folder with that source>. CLAUDE_LOG=<file>: one line per request with time and tokens
HERE=$(cd "$(dirname "$0")/../old-tools" && pwd); cd "$ARIEL"
export PYTHONPATH=src SRC=src SKYDIVE_ALLOWED_HOSTS=testserver QUIET_FOR=0 SKYDIVE_DS_DIALECT=claude SKYDIVE_MODEL=${2:-claude-haiku-5-5} SKYDIVE_API_BASE_URL=https://api.anthropic.com
exec .venv/bin/python -B $HERE/work.py $1
