"""Learns the user's voice for audio/voice_id.py (our tool).

learn_voice.py me.pcm [more.pcm …] [--others video.pcm …] [--save voice/me.json]
Raw 16 kHz mono PCM16. Cuts the recordings into sentences the way Ariel does and shows how alike they are; with --save
it keeps 256 numbers for sentences and 256 for single words, no sound. Shows no words.
"""
import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from skydive_agent.audio.gain import AutoGain  # noqa: E402
from skydive_agent.audio.vad import make_vad  # noqa: E402
from skydive_agent.audio.voice_id import VoiceID, spoken  # noqa: E402
from skydive_agent.config import load_config  # noqa: E402

cfg = load_config(ROOT / "config.toml")


def sentences(pcm: bytes) -> list[bytes]:
    vad, gain, out = make_vad(cfg.vad), AutoGain(), []
    pcm += bytes(32000)  # the last sentence ends too
    for i in range(0, len(pcm), 1280):
        out += [spoken(e.pcm, cfg.vad.hangover_ms) for e in vad.feed(gain.apply(pcm[i:i + 1280], 16000)) if e.kind == "speech_end"]
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("me", nargs="+", type=Path)
    ap.add_argument("--others", nargs="*", default=[], type=Path)
    ap.add_argument("--save", type=Path)
    ap.add_argument("--threshold", type=float)
    a = ap.parse_args()
    net = VoiceID(ROOT / "voice/wespeaker34.onnx", Path("/nonexistent"))
    mine = [(len(p) / 32, e) for f in a.me for p in sentences(f.read_bytes()) if (e := net.voice(p)) is not None]
    if not mine:
        sys.exit("no speech found")

    def centres(rows):
        """One for sentences and one for single words: the same person sounds a little different in them."""
        long, short = [e for ms, e in rows if ms >= 800], [e for ms, e in rows if ms < 800]
        means = [np.mean(part, 0) for part in (long, short) if len(part) >= 3 or len(part) == len(rows)] or [np.mean([e for _, e in rows], 0)]
        return np.array([m / np.linalg.norm(m) for m in means])

    print("the user, each against all the others:")
    for i, (ms, e) in enumerate(mine):
        rest = mine[:i] + mine[i + 1:]
        print(f"  {ms:5.0f} ms  {float((centres(rest) @ e).max()) if rest else 1:.2f}")
    me = centres(mine)
    for f in a.others:
        print(f"{f.name}:")
        for p in sentences(f.read_bytes()):
            if (e := net.voice(p)) is not None:
                print(f"  {len(p) / 32:5.0f} ms  {float((me @ e).max()):.2f}")
    if a.save:
        if a.threshold is None:
            sys.exit("--save needs --threshold")
        a.save.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(a.save, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as out:
            json.dump({"threshold": a.threshold, "voices": [[round(float(v), 5) for v in m] for m in me]}, out)
        print("saved", a.save)


if __name__ == "__main__":
    main()
