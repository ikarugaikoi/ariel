#!/bin/zsh
# WORK=<folder with engine/ and models/> engine.sh <command…>: starts the engine on port 19095, waits until it can be used, runs the command, ends the engine. Env: CAP (slices), MODEL, CTX, ENGINE
W=$WORK; E=${ENGINE:-$W/engine/build/bin/llama-omni-server}; L=${LOGF:-$(mktemp -t o55engine)}
export OMNI_SLICE_CAP=${CAP:-1} OMNI_TTS_RETRY_FIRST=1 OMNI_O5_WINDOW_MODE=capacity OMNI_O5_EAGER_PCM=1 OMNI_O5_AUDIO_GRACE_MS=120 OMNI_O5_REQUIRE_PROMPT_CACHE=1
$E -m ${MODEL:-$W/models/MiniCPM-o-5_5-Q4_K_M.gguf} -ngl 99 -c ${CTX:-16384} -b 2048 -ub ${UB:-512} -t 4 --seed 123 --host 127.0.0.1 --port 19095 > $L 2>&1 & P=$!
for i in {1..120}; do curl -s -m 1 http://127.0.0.1:19095/health >/dev/null && break; sleep .5; done; O=$(mktemp -d)
curl -s --max-time 120 -H 'Content-Type: application/json' -d "{\"media_type\":2,\"duplex_mode\":true,\"use_tts\":false,\"fc_mode\":true,\"vision_backend\":\"metal\",\"vision_coreml_model_path\":\"\",\"output_dir\":\"$O\"}" http://127.0.0.1:19095/v1/stream/omni_init >/dev/null || tail -5 $L
zsh -c "$*"; R=$?; kill $P; wait $P 2>/dev/null; exit $R
