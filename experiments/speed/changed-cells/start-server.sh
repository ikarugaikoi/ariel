#!/bin/zsh
# start-server.sh start | stop: Splash with the patch, on port 8037, beside the server you use.
# SPLASH = an installed build of the patched source, MODEL = the folder with the .gguf and mmproj files, DRAFT = the draft model
# SPLASH_PIECE_FILE: the setting, read again for every picture (see changed-text.py). SPLASH_PIECE_SAY=1: one line in the log for every picture
B=${0:A:h}; P=$SPLASH; M=$MODEL; export SPLASH_PIECE_FILE=$B/setting.txt SPLASH_PIECE_SAY=1
export PYTHONDONTWRITEBYTECODE=1 HF_HUB_OFFLINE=1 ORT_DISABLE_TELEMETRY=1; unset PYTHONHOME PYTHONPATH
if [[ $1 == stop ]]; then [[ -s $B/server.pid ]] && kill -TERM $(<$B/server.pid); : > $B/server.pid; exit 0; fi
lsof -nP -iTCP:8037 -sTCP:LISTEN >/dev/null && { echo "port 8037 is in use"; exit 1; }
G=$(ls $M/*.gguf | grep -v mmproj | head -1); V=$(ls $M/mmproj*.gguf); cd $P; t=$(date +%s)
nohup $P/python/bin/python3 -u $P/install/launcher.py serve --model ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF:IQ3_S --model-dir $M --mmproj $V --offline --draft-model $DRAFT --host 127.0.0.1 --port 8037 --no-webui \
  --idle-release off --kv-format int8 --activations bf16 --served-model-name q4t --max-context 90000 --max-concurrent-requests 1 --max-memory 24696061952 --max-cache-disk 0 >> $B/server.log 2>&1 &
p=$!; echo $p > $B/server.pid
for i in {1..50}; do curl -s -m 2 http://127.0.0.1:8037/v1/models 2>/dev/null | grep -q q4t && { echo "ready in $(( $(date +%s)-t )) s"; exit 0; }; kill -0 $p 2>/dev/null || { echo died; tail -12 $B/server.log; exit 1; }; sleep 1; done; echo "still loading"; tail -3 $B/server.log
