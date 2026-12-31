#!/bin/zsh
# one-round.sh <name> <sets…>: two versions do the same tasks at the same time, two lanes each; what is done is not done again.
# OLD, NEW = the src folders of the two versions (today: two copies of this repository, one with think_ahead = false in config.toml)
cd "$(dirname "$0")/../../../bench/desktop"; PY=../../.venv/bin/python; export TIMED=1 LIMIT=60; N=$1; shift
for s in $@; do
  for i in 0 1; do
    SRC=$OLD $PY -B run.py o$N-$s --set $s --after --rest --shard $i/2 >> runs/o$N-$s.txt 2>&1 &
    SRC=$NEW $PY -B run.py n$N-$s --set $s --after --rest --shard $i/2 >> runs/n$N-$s.txt 2>&1 &
  done; wait; echo "$(date +%T) $s $(grep RESULT runs/o$N-$s.txt | tail -2 | tr '\n' ' ') | $(grep RESULT runs/n$N-$s.txt | tail -2 | tr '\n' ' ')" >> runs/$N.done
done
