"""two_models.py <folder>: the quick model alone, and the exact one behind it, on the same sentences; at normal loudness and 45 dB quieter, and
whether noise is taken for speech. The folder: 01.wav, 02.wav ... (16 kHz mono) and lines.txt with what is said in each. No server, no sound."""
import asyncio, re, sys, wave
import numpy as np
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]; sys.path.insert(0, str(ROOT / "src")); sys.dont_write_bytecode = True
from skydive_agent.config import load_config
from skydive_agent.audio.vad import make_vad
from skydive_agent.audio.gain import AutoGain
from skydive_agent.audio.asr import ASR
from skydive_agent.api.voice_turn import filler as noise
D = Path(sys.argv[1]); C = load_config(str(ROOT / 'config.toml')); L = (D / 'lines.txt').read_text().splitlines(); n = lambda t: re.sub(r'\W', '', t).lower()
def load(i):
    with wave.open(str(D / f'{i:02d}.wav')) as f: return np.frombuffer(f.readframes(f.getnframes()), np.int16) / 32768
def segs(x):
    v = make_vad(C.vad); g = AutoGain(); p = (np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes(); out = []
    for i in range(0, len(p), 1280): out += [e.pcm for e in v.feed(g.apply(p[i:i + 1280], 16000)) if e.kind == 'speech_end']
    return out
async def main():
    a = ASR(C.asr); await a.prewarm(); r = np.random.default_rng(0)
    while a._final and not a._final._ready: await asyncio.sleep(.2)
    for db in (0, -45):
        hit = quick = ok = 0
        for i, l in enumerate(L, 1):
            x = load(i) * 10 ** (db / 20); x = np.concatenate([np.zeros(16000), x, np.zeros(16000)]); x += r.normal(0, 1.5e-4, len(x)); s = segs(x); hit += bool(s)
            if s: p = b''.join(s); quick += n((await a.transcribe(p, 16000)).text) == n(l); ok += n((await a.transcribe_final(p, 16000)).text) == n(l)
        print(f'{db:4} dB: noticed {hit}/{len(L)}, exact: quick model {quick}, with the exact one behind it {ok}', flush=True)
    for name, lv in (('quiet room', 1.5e-4), ('fan', 1.5e-3), ('loud fan', 8e-3)):
        s = segs(np.convolve(r.normal(0, 1, 16000 * 30), np.ones(6) / 6 ** .5, 'same') * lv)
        t = [(await a.transcribe_final(q, 16000)).text for q in s]; print(f'30 s {name}: {len(s)} segments, taken as requests {sum(not noise(q) for q in t)}')
    await a.aclose()
asyncio.run(main())
