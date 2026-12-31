"""Qwen3-ASR in its own process (our patch). Run by `final_asr.py` with the separate `asr-venv`; needs no skydive_agent.

One request per line on stdin: {"bytes": N, "hotwords": [...]} followed by N bytes of 16 kHz mono PCM16.
One JSON line per answer on stdout. Ends when stdin closes, so it never outlives the brain.
"""
import json
import os
import sys
import time


def main() -> None:
    out = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)  # library chatter must not mix with the answers
    import numpy as np
    from mlx_audio.stt.utils import load_model
    import mlx.core as mx
    # Every length of speech leaves its own freed buffers behind and mlx keeps them all: 13 GB after an hour.
    # 2 GB keeps the speed (1 GB: +5 ms, 0.5 GB: +15 ms a request).
    mx.set_cache_limit(2 << 30)
    model = load_model(sys.argv[1])

    def greedy(audio, words, draft):
        from mlx_audio.stt.utils import merge_hotwords
        m = getattr(model, "_model", model)
        context = merge_hotwords(None, words)
        eos = m._eos_token_ids()
        # Verify autoregressive prefix in one causal pass. Never reuse the prefix audio's KV cache.
        start = time.perf_counter()
        feat, mask, n = m._preprocess_audio(audio)
        ids = m._build_prompt(n, None, context)
        embeddings = m._build_inputs_embeds(ids, m.get_audio_features(feat, mask))
        if draft:
            proposal = m.model.embed_tokens(mx.array([draft]))
            embeddings = mx.concatenate([embeddings, proposal], axis=1)
        cache = m.make_cache()
        hidden = m.model(inputs_embeds=embeddings, cache=cache)[:, -(1 + len(draft)):, :]
        logits = m.lm_head(hidden) if m.lm_head is not None else m.model.embed_tokens.as_linear(hidden)
        pred = mx.argmax(logits, axis=-1)[0].tolist()
        prefilled = time.perf_counter()
        k = 0
        while k < len(draft) and pred[k] == draft[k] and draft[k] not in eos:
            k += 1

        # Even under python -O every layer must forget all rejected tokens.
        remove = len(draft) - k
        for layer in cache:
            if remove and layer.trim(remove) != remove:
                raise ValueError("cache cannot trim")
        seq = list(draft[:k])
        token = pred[k]
        while token not in eos and len(seq) < 40 + len(audio) // 16000 * 12:
            seq.append(token)
            token = int(mx.argmax(m(mx.array([[token]]), cache=cache)[0, -1]).item())
        text = m._tokenizer.decode(seq, skip_special_tokens=True)
        return dict(text=m.extract_language(text)[1].strip(), tokens=seq, accepted=k,
                    prefill_ms=round(1000 * (prefilled - start)),
                    decode_ms=round(1000 * (time.perf_counter() - prefilled)))

    def hear(pcm, req):
        audio = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
        words = req.get("hotwords") or []
        limit = 40 + len(pcm) // 32000 * 12
        if req.get("op") == "draft" or "draft" in req:
            try:
                draft = req.get("draft") or []
                if len(draft) <= limit and all(type(t) is int and 0 <= t < 152064 for t in draft):
                    return greedy(audio, words, draft)
            except Exception as exc:
                print(f"Verifier incompatible: {type(exc).__name__}", file=sys.stderr)
        text = model.generate(mx.array(audio), hotwords=words or None, max_tokens=limit).text
        return dict(text=text, tokens=[], accepted=0)

    hear(bytes(32000), {})
    first = hear(bytes(32000), {"op": "draft"})
    if first.get("tokens"):
        hear(bytes(32000), {"draft": first["tokens"]})
    print(json.dumps({"ready": True}), file=out, flush=True)
    inp = sys.stdin.buffer
    while line := inp.readline():
        req = json.loads(line)
        pcm = inp.read(req["bytes"])
        if len(pcm) != req["bytes"]:
            break
        try:
            answer = hear(pcm, req)
        except Exception as exc:
            answer = {"error": f"{type(exc).__name__}: {exc}"}
        print(json.dumps(answer, ensure_ascii=False), file=out, flush=True)


if __name__ == "__main__":
    main()
