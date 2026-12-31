#!/bin/bash
# the same questions to both models, one after the other. Needs the source of 29 December, see ../old-tools
# ARIEL=<folder with that source>  OUT=<folder for the results>  GLIMMER=<address of a server with Glimmer 1.5>  BENCH=<pictures and targets, see ../prompt-length>
HERE=$(cd "$(dirname "$0")/../old-tools" && pwd); cd "$ARIEL"; export PYTHONPATH=src SRC=src SKYDIVE_ALLOWED_HOSTS=testserver QUIET_FOR=3
G=(env SKYDIVE_API_BASE_URL=${GLIMMER:-http://127.0.0.1:8017/v1} SKYDIVE_MODEL=glimmer15)
P=.venv/bin/python
$P -B $HERE/describe_bench.py now 60 700 > $OUT/d_qwen.txt 2>&1; "${G[@]}" $P -B $HERE/describe_bench.py now 60 700 > $OUT/d_glim.txt 2>&1
$P -B $HERE/clicks_by_name.py > $OUT/c_qwen.txt 2>&1; "${G[@]}" $P -B $HERE/clicks_by_name.py > $OUT/c_glim.txt 2>&1
for s in 1 2; do $P -B $HERE/work.py $s > $OUT/w_qwen$s.txt 2>&1; "${G[@]}" $P -B $HERE/work.py $s > $OUT/w_glim$s.txt 2>&1; done
echo ALL DONE
