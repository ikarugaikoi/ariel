"""Whose voice is it? (our module) Ariel listens all day, so a video on a phone nearby must not give orders.

A small network (WeSpeaker ResNet34, CPU, ~20 ms) turns a sentence into 256 numbers that describe the voice, not the
words. They are compared with the user's own, learned once by `tools/learn_voice.py` and kept only on this Mac.
Without a learned voice everybody is heard, as before.
"""
from __future__ import annotations

import json
import threading
from pathlib import Path

import numpy as np

RATE = 16000


def _mel_bank(bins: int = 80, size: int = 512, low: float = 20.0) -> np.ndarray:
    mel = lambda f: 1127.0 * np.log(1.0 + f / 700.0)  # noqa: E731
    edges = np.linspace(mel(low), mel(RATE / 2), bins + 2)
    at = mel(np.arange(size // 2) * RATE / size)[None]
    up = (at - edges[:-2, None]) / (edges[1:-1] - edges[:-2])[:, None]
    down = (edges[2:, None] - at) / (edges[2:] - edges[1:-1])[:, None]
    return np.maximum(0, np.minimum(up, down)).astype(np.float32)


_BANK = _mel_bank()
_WINDOW = np.hamming(400).astype(np.float32)


def features(x: np.ndarray) -> np.ndarray:
    """The same log-mel features as Kaldi, which the network was trained on."""
    frames = np.lib.stride_tricks.sliding_window_view(x.astype(np.float32) * 32768, 400)[::160]
    frames = frames - frames.mean(1, keepdims=True)
    frames = np.concatenate((frames[:, :1] * 0.03, frames[:, 1:] - 0.97 * frames[:, :-1]), 1) * _WINDOW
    power = np.abs(np.fft.rfft(frames, 512)[:, :256]) ** 2
    out = np.log(np.maximum(power @ _BANK.T, 1.1920929e-07)).astype(np.float32)
    return out - out.mean(0)


SURE_MS = 1000.0
OTHERS_S = 60.0  # somebody else spoke within this time: a video is probably still on


def verdict(like: float | None, ms: float, threshold: float) -> bool | None:
    """Is it the user? None = too short to tell."""
    if like is None:
        return None
    if like >= threshold:
        return True
    return False if ms >= SURE_MS or like < threshold / 2 else None


def spoken(pcm16: bytes, hangover_ms: float) -> bytes:
    """A finished sentence without the quiet end, which Silero measures in windows of 32 ms."""
    return pcm16[:-(-int(-hangover_ms // 32)) * 1024]


_shared: dict[tuple, VoiceID | None] = {}


def shared(model: str, me: str) -> VoiceID | None:
    """One network for all sessions; None when the user's voice has not been learned."""
    if not model or not me or not Path(me).is_file():
        return None
    key = (model, me, Path(me).stat().st_mtime)  # learned again: loaded again
    if key not in _shared:
        try:
            _shared[key] = VoiceID(Path(model), Path(me))
        except Exception as exc:  # hearing everybody is better than hearing nobody
            print(f"[voice id] off: {type(exc).__name__}: {exc}", flush=True)
            _shared[key] = None
        if _shared[key]:
            print("[voice id] on", flush=True)
    return _shared[key]


class VoiceID:
    def __init__(self, model: Path, profile: Path):
        import onnxruntime as ort
        opts = ort.SessionOptions()
        opts.intra_op_num_threads, opts.inter_op_num_threads = 2, 1
        self._net = ort.InferenceSession(str(model), providers=["CPUExecutionProvider"], sess_options=opts)
        self._lock = threading.Lock()
        saved = json.loads(profile.read_text(encoding="utf-8")) if profile.is_file() else {}
        self.me = np.asarray(saved.get("voices", []), np.float32).reshape(-1, 256)
        self.threshold = float(saved.get("threshold", 0.5))

    def voice(self, pcm16: bytes) -> np.ndarray | None:
        """256 numbers of length 1, or None when there is too little sound to tell."""
        x = np.frombuffer(pcm16[:len(pcm16) // 2 * 2], np.int16).astype(np.float32) / 32768
        if len(x) < RATE * 0.4:
            return None
        with self._lock:
            e = self._net.run(None, {"feats": features(x[-RATE * 10:])[None]})[0][0]
        return e / max(float(np.linalg.norm(e)), 1e-9)

    def likeness(self, pcm16: bytes) -> float | None:
        """1 = exactly the user's voice, around 0 = somebody else."""
        e = self.voice(pcm16)
        return None if e is None or not len(self.me) else float((self.me @ e).max())
