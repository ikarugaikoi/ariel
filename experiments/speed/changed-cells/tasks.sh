#!/bin/zsh
# tasks.sh <sets…>: whole jobs on the made-up desktop, set by set in turn with whole pictures and with changed cells only, one at a time so that the times are right
B=${0:A:h}; export BRAIN="http://127.0.0.1:8037/v1 q4t" TIMED=1 LIMIT=60
cd $B/../../../bench/desktop; PY=../../.venv/bin/python; mkdir -p runs
for s in $@; do for how in ${=ARMS:-whole changed}; do
  [[ $how == whole* ]] && echo "0 4 0" > $B/setting.txt || echo "0.6 4 8" > $B/setting.txt
  $PY -B run.py $how-$s --set $s --after --rest >> runs/$how-$s.txt 2>&1; echo "$(date +%T) $how $s $(grep RESULT runs/$how-$s.txt | tail -1)" >> runs/tasks.done
done; done; echo "$(date +%T) done" >> runs/tasks.done
