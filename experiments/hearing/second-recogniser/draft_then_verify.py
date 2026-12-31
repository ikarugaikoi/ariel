"""<asr-venv>/bin/python draft_then_verify.py <folder of the model> <16 kHz mono wav files>
Qwen3-ASR decides on a draft while the speaker is still in the pause after the sentence; when all the sound is there, the draft is checked in one
pass instead of being written word by word. Same text as without a draft? How much time after the last sound? No network, no desktop, no sound."""
import json, os, statistics as st, sys, time, wave
os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1', TOKENIZERS_PARALLELISM='false')
import numpy as np
import mlx.core as mx
from mlx_audio.stt.utils import load_model, merge_hotwords
model = load_model(sys.argv[1]); m = getattr(model, '_model', model); words = []  # names to expect
context = merge_hotwords(None, words); eos = m._eos_token_ids()
def stock(audio): return model.generate(mx.array(audio), max_tokens=40 + len(audio) // 16000 * 12, hotwords=words or None).text

def greedy(audio, draft=()):
    # Verify autoregressive prefix in one causal pass. Never reuse the prefix audio's KV cache.
    feat, mask, n = m._preprocess_audio(audio)
    ids = m._build_prompt(n, None, context)
    embeddings = m._build_inputs_embeds(ids, m.get_audio_features(feat, mask))
    if draft: embeddings = mx.concatenate([embeddings, m.model.embed_tokens(mx.array([draft]))], axis=1)
    cache = m.make_cache()
    h = m.model(inputs_embeds=embeddings, cache=cache)[:, -(1 + len(draft)):, :]
    logits = m.lm_head(h) if m.lm_head is not None else m.model.embed_tokens.as_linear(h)
    pred = mx.argmax(logits, axis=-1)[0].tolist()
    k = 0
    while k < len(draft) and pred[k] == draft[k]: k += 1
    for c in cache:
        if len(draft) > k: assert c.trim(len(draft) - k) == len(draft) - k
    seq = list(draft[:k]); token = pred[k]
    while token not in eos and len(seq) < 40 + len(audio) // 16000 * 12:
        seq.append(token); token = int(mx.argmax(m(mx.array([[token]]), cache=cache)[0, -1]).item())
    return m.extract_language(m._tokenizer.decode(seq, skip_special_tokens=True))[1].strip(), seq, k

def timed(fn, *args):
    mx.synchronize(); start = time.perf_counter(); result = fn(*args); mx.synchronize()
    return result, round(1000 * (time.perf_counter() - start), 2)

def sample(path):
    with wave.open(path) as f: x = np.frombuffer(f.readframes(f.getnframes()), np.int16).astype('float32') / 32768
    nz = np.flatnonzero(np.abs(x) > .01)
    return np.concatenate([x[max(0, nz[0] - 800):nz[-1] + 1], np.zeros(5120, 'float32')])  # with the 320 ms of quiet the detector waits for

x = sample(sys.argv[2]); stock(x); _, d, _ = greedy(x[:-7680]); greedy(x, d); rows = []  # warm up
for i, path in enumerate(sys.argv[2:]):
    x = sample(path); (_, d, _), cost = timed(greedy, x[:-7680])  # the draft ends 160 ms before the last loud sound
    methods = {'stock': (stock, x), 'verify': (greedy, x, d)}
    result = {k: timed(*methods[k]) for k in (list(methods)[i % 2:] + list(methods)[:i % 2])}
    (v, seq, k), verify = result['verify']; ref, whole = result['stock']
    rows.append(dict(id=i + 1, ms_whole=whole, ms_draft=cost, ms_verify=verify, draft_tokens=len(d), kept=k, tokens=len(seq), same_text=v == ref.strip())); print(json.dumps(rows[-1]), flush=True); mx.clear_cache()
for k in ('ms_whole', 'ms_draft', 'ms_verify'): print(k, 'median', st.median(r[k] for r in rows))
print('same text', sum(r['same_text'] for r in rows), '/', len(rows))
