"""Runs Ariel's two speech models over the clips, with a given word list. WORDS=<list.json> hear.py <out.json> <voices, e.g. 2,3>"""
import asyncio, json, os, re, sys, subprocess, contextlib, io
from pathlib import Path
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[2]
sys.path[:0] = [str(ROOT / "src"), str(HERE)]; sys.dont_write_bytecode = True
from items import ITEMS
from skydive_agent.config import load_config
from skydive_agent.audio.asr import ASR
from skydive_agent import local_words as w
if os.environ.get("WORDS"): w._FILE = Path(os.environ["WORDS"]).resolve()
out, voices = Path(sys.argv[1]).resolve(), sys.argv[2].split(",")
norm = lambda s: re.sub(r"[\W_]+", "", s).lower()
def pcm(f):
    # half a second of quiet on both sides, as after the voice detector
    return subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-af", "adelay=250,apad=pad_dur=0.4", "-ar", "16000", "-ac", "1", "-f", "s16le", "-"], capture_output=True, check=True).stdout
async def main():
    os.chdir(ROOT); asr = ASR(load_config(str(ROOT / "config.toml")).asr); await asr.prewarm()
    for _ in range(300):
        if asr._final and asr._final._ready: break
        await asyncio.sleep(.2)
    assert asr._final and asr._final._ready, "the exact model is needed: scripts/setup_models.sh"
    res = {}
    for i, text, need in ITEMS:
        for v in voices:
            f = HERE / f"wav/{i}_v{v}.wav"
            if not f.exists(): continue
            p = pcm(str(f))
            with contextlib.redirect_stdout(io.StringIO()):
                q, t = (await asr.transcribe(p, 16000)).text, (await asr.transcribe_final(p, 16000)).text
            right = (lambda x: any(norm(n) in norm(x) for n in need)) if need else (lambda x: norm(x) == norm(text))
            res[f"{i}_{v}"] = dict(said=text, quick=q, final=t, ok=right(t), qok=right(q))
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1)); await asr.aclose()
    for z in "afgp": k = [r for i, r in res.items() if i[0] == z]; print(dict(a="names", f="commands", g="near words", p="ordinary sentences")[z], sum(r["ok"] for r in k), "/", len(k))
asyncio.run(main())
