"""Makes a quiet microphone loud enough (our patch).

Skipping Apple's voice processing on AirPods opens the mic ~25 s sooner but also loses its automatic gain, and speech
45 dB down was never noticed at all. Only ever turns the sound up; loud input passes unchanged.
"""
from __future__ import annotations

import numpy as np


class AutoGain:
    TARGET = 0.08     # speech level to aim for (RMS, about -22 dBFS)
    MAX = 60.0        # at most +36 dB
    HALF_LIFE_S = 12.0

    def __init__(self) -> None:
        self._loudest = 0.0
        self._gain = self.MAX

    def apply(self, pcm16: bytes, rate: int) -> bytes:
        x = np.frombuffer(pcm16, dtype=np.int16).astype(np.float32) / 32768.0
        if not len(x):
            return pcm16
        rms = float(np.sqrt(np.mean(x * x)))
        self._loudest = max(rms, self._loudest * 0.5 ** (len(x) / rate / self.HALF_LIFE_S))
        wanted = min(self.MAX, max(1.0, self.TARGET / max(self._loudest, 1e-6)))
        start, self._gain = self._gain if wanted > self._gain else wanted, wanted  # down at once, up smoothly
        if start <= 1.0 and wanted <= 1.0:
            return pcm16
        y = x * np.linspace(start, wanted, len(x), dtype=np.float32)
        return (np.clip(y, -0.99, 0.99) * 32767).astype(np.int16).tobytes()
