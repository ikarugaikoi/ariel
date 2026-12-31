#!/bin/zsh
# run_set.sh <name> <set> <"address model"> <off|low>: one set of bench/desktop, three tasks at once, in Venus's form of tool calls
# e.g. run_set.sh venus-off set5 "http://127.0.0.1:8041/v1 venus" off     The answers land in bench/desktop/runs/<name>-<set>
HERE=${0:A:h}; R=$HERE/../../..; cd $R/bench/desktop; export BRAIN=$3 SKYDIVE_THINKS=$4 SKYDIVE_FREE=1 TIMED=1 LIMIT=60 PYTHONPATH=$HERE:$R/src PYTHONDONTWRITEBYTECODE=1
for i in 0 1 2; do $R/.venv/bin/python -c "import runpy, sys, translate; sys.argv = sys.argv[1:]; runpy.run_path('run.py', run_name='__main__')" run.py $1-$2 --set $2 --after --rest --thinks $4 --shard $i/3 & done; wait
