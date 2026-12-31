# Modified for Ariel in 2026; the original is MiniSkydive (MiG-NJU), Apache-2.0. See NOTICE.
"""When somebody speaks: Silero, a small network, or by loudness alone where that is missing."""
from __future__ import annotations

import array
import importlib.util
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Literal, Protocol, runtime_checkable

from ..config import SUPPORT, VADConfig


def rms_dbfs(pcm16: bytes) -> float:
    if len(pcm16) < 2:
        return -120.0
    samples = array.array("h")
    samples.frombytes(pcm16[: len(pcm16) - (len(pcm16) % 2)])
    if not samples:
        return -120.0
    mean_sq = sum(s * s for s in samples) / len(samples)
    if mean_sq <= 0:
        return -120.0
    return 20.0 * math.log10(math.sqrt(mean_sq) / 32768.0)


@dataclass(frozen=True)
class VADEvent:
    kind: Literal["speech_start", "speech_partial", "speech_end"]
    pcm: bytes
    duration_ms: float
    speech_prob: float | None = None


@runtime_checkable
class StreamingVAD(Protocol):
    backend_name: str

    @property
    def in_speech(self) -> bool: ...
    def reset(self) -> None: ...
    def feed(self, pcm16: bytes) -> list[VADEvent]: ...
    def flush(self) -> list[VADEvent]: ...


class EnergyVAD:
    backend_name = "energy"

    def __init__(self, cfg: VADConfig | None = None):
        self.cfg = cfg or VADConfig()
        self._bytes_per_ms = self.cfg.sample_rate * 2 / 1000.0
        self._in_speech = False
        self._voiced_ms = 0.0
        self._silence_ms = 0.0
        self._pre_roll = bytearray()
        self._utterance = bytearray()
        self._last_partial_ms = 0.0

    @property
    def in_speech(self) -> bool:
        return self._in_speech

    def reset(self) -> None:
        self._in_speech = False
        self._voiced_ms = 0.0
        self._silence_ms = 0.0
        self._pre_roll.clear()
        self._utterance.clear()
        self._last_partial_ms = 0.0

    def feed(self, pcm16: bytes) -> list[VADEvent]:
        if len(pcm16) < 2:
            return []
        chunk = pcm16[: len(pcm16) - (len(pcm16) % 2)]
        dur_ms = len(chunk) / self._bytes_per_ms
        voiced = rms_dbfs(chunk) >= self.cfg.speech_dbfs
        events: list[VADEvent] = []

        if not self._in_speech:
            if voiced:
                self._voiced_ms += dur_ms
                self._pre_roll.extend(chunk)
                if self._voiced_ms >= self.cfg.start_ms:
                    self._in_speech = True
                    self._silence_ms = 0.0
                    self._last_partial_ms = 0.0
                    initial = bytes(self._pre_roll)
                    self._pre_roll.clear()
                    self._utterance = bytearray(initial)
                    events.append(VADEvent("speech_start", initial, len(initial) / self._bytes_per_ms))
            else:
                self._voiced_ms = 0.0
                self._pre_roll.clear()
            return events

        self._utterance.extend(chunk)
        total_ms = len(self._utterance) / self._bytes_per_ms
        if voiced:
            self._silence_ms = 0.0
            if (
                total_ms >= self.cfg.partial_min_ms
                and (total_ms - self._last_partial_ms) >= self.cfg.partial_interval_ms
            ):
                self._last_partial_ms = total_ms
                events.append(VADEvent("speech_partial", bytes(self._utterance), total_ms))
        else:
            self._silence_ms += dur_ms
            if self._silence_ms >= self.cfg.hangover_ms:
                full = bytes(self._utterance)
                self.reset()
                events.append(VADEvent("speech_end", full, total_ms))
        return events

    def flush(self) -> list[VADEvent]:
        if not self._in_speech or not self._utterance:
            self.reset()
            return []
        full = bytes(self._utterance)
        total_ms = len(full) / self._bytes_per_ms
        self.reset()
        return [VADEvent("speech_end", full, total_ms)]


def _silero_file(given: str = "") -> Path:
    """The one that is named, one put beside the other models, or the one of the installed package."""
    package = importlib.util.find_spec("silero_vad")
    inside = Path(package.submodule_search_locations[0]).rglob("silero_vad.onnx") if package and package.submodule_search_locations else ()
    for file in [Path(given).expanduser()] if given else [SUPPORT / "models" / "silero_vad.onnx", *sorted(inside)]:
        if file.is_file():
            return file
    raise FileNotFoundError(f"no Silero model{f' at {given}' if given else '; run `pip install --no-deps silero-vad`'}")


class _SileroOnnxScorer:
    def __init__(self, model_path: Path, sample_rate: int = 16000):
        import numpy as np
        import onnxruntime as ort

        self._np = np
        self.sample_rate = sample_rate
        self.context_samples = 64 if sample_rate == 16000 else 32
        opts = ort.SessionOptions()
        opts.inter_op_num_threads = 1
        opts.intra_op_num_threads = 1
        self._sess = ort.InferenceSession(str(model_path), providers=["CPUExecutionProvider"], sess_options=opts)
        self._input_names = [i.name for i in self._sess.get_inputs()]
        self.reset_states()

    def reset_states(self) -> None:
        np = self._np
        self._state = np.zeros((2, 1, 128), dtype=np.float32)
        self._context = np.zeros((1, self.context_samples), dtype=np.float32)

    def score(self, pcm16_window: bytes) -> float:
        np = self._np
        wav = np.frombuffer(pcm16_window, dtype=np.int16).astype(np.float32) / 32768.0
        x = wav.reshape(1, -1)
        if "state" in self._input_names:
            inp = np.concatenate([self._context, x], axis=1)
            out, self._state = self._sess.run(
                None,
                {"input": inp, "state": self._state, "sr": np.array(self.sample_rate, dtype=np.int64)},
            )
            self._context = inp[:, -self.context_samples :]
            return float(out[0][0])
        out, h, c = self._sess.run(
            None,
            {"input": x, "sr": np.array(self.sample_rate, dtype=np.int64), "h": self._state[0:1], "c": self._state[1:2]},
        )
        self._state = np.concatenate([h, c], axis=0)
        return float(out[0][0])


class SileroVAD:
    backend_name = "silero"

    def __init__(self, cfg: VADConfig | None = None, *, prob_fn: Callable[[bytes], float] | None = None):
        self.cfg = cfg or VADConfig()
        if self.cfg.sample_rate not in (8000, 16000):
            raise ValueError(f"SileroVAD requires 8000 or 16000 Hz, got {self.cfg.sample_rate}")
        self._window_bytes = (512 if self.cfg.sample_rate == 16000 else 256) * 2
        self._bytes_per_ms = self.cfg.sample_rate * 2 / 1000.0
        self._window_ms = self._window_bytes / self._bytes_per_ms
        self._scorer: _SileroOnnxScorer | None = None
        if prob_fn is not None:
            self._prob_fn = prob_fn
        else:
            self._scorer = _SileroOnnxScorer(_silero_file(self.cfg.silero_model_path), self.cfg.sample_rate)
            self._prob_fn = self._scorer.score
        self._lead = bytearray()
        self._prefix = b""
        self._pending = bytearray()
        self._in_speech = False
        self._voiced_ms = 0.0
        self._silence_ms = 0.0
        self._pre_roll = bytearray()
        self._utterance = bytearray()
        self._last_partial_ms = 0.0

    @property
    def in_speech(self) -> bool:
        return self._in_speech

    @property
    def onset_pending(self) -> bool:
        return not self._in_speech and self._voiced_ms > 0

    @property
    def tail_ms(self) -> float:
        return self._silence_ms

    def verification_pcm(self) -> bytes:
        """A candidate after five quiet Silero windows, without closing the segment."""
        if 160 <= self._silence_ms <= 224 and self.cfg.hangover_ms >= 256:
            return bytes(self._utterance)
        return b""

    def draft_pcm(self) -> bytes:
        if 32 <= self._silence_ms <= 128 and len(self._utterance) >= self._bytes_per_ms * 350:
            return bytes(self._utterance)
        return b""

    def reset(self) -> None:
        self._lead.clear()
        self._prefix = b""
        self._pending.clear()
        self._in_speech = False
        self._voiced_ms = 0.0
        self._silence_ms = 0.0
        self._pre_roll.clear()
        self._utterance.clear()
        self._last_partial_ms = 0.0
        if self._scorer is not None:
            self._scorer.reset_states()

    def feed(self, pcm16: bytes) -> list[VADEvent]:
        if len(pcm16) < 2:
            return []
        self._pending.extend(pcm16[: len(pcm16) - (len(pcm16) % 2)])
        events: list[VADEvent] = []
        while len(self._pending) >= self._window_bytes:
            win = bytes(self._pending[: self._window_bytes])
            del self._pending[: self._window_bytes]
            prob = self._prob_fn(win)
            # Combine neural speech probability with a near-field RMS energy floor
            # so quiet residual speaker echo after AEC cannot falsely trigger VAD.
            energy_ok = True if self._scorer is None else (rms_dbfs(win) >= self.cfg.speech_dbfs)
            voiced = energy_ok and (prob >= self.cfg.silero_threshold)
            if not self._in_speech:
                if voiced:
                    self._voiced_ms += self._window_ms
                    self._pre_roll.extend(win)
                    if self._voiced_ms >= self.cfg.start_ms:
                        self._in_speech = True
                        self._silence_ms = 0.0
                        self._last_partial_ms = 0.0
                        self._prefix = bytes(self._lead)
                        self._lead.clear()
                        initial = bytes(self._pre_roll)
                        self._pre_roll.clear()
                        self._utterance = bytearray(initial)
                        events.append(VADEvent("speech_start", initial, len(initial) / self._bytes_per_ms, prob))
                        if self._voiced_ms >= self.cfg.partial_min_ms:
                            self._last_partial_ms = self._voiced_ms
                            events.append(VADEvent("speech_partial", self._prefix + initial, self._voiced_ms, prob))
                else:
                    self._lead.extend(self._pre_roll)
                    self._lead.extend(win)
                    del self._lead[:-5 * self._window_bytes]
                    self._voiced_ms = 0.0
                    self._pre_roll.clear()
                continue
            self._utterance.extend(win)
            total_ms = len(self._utterance) / self._bytes_per_ms
            if voiced:
                self._silence_ms = 0.0
                if (
                    total_ms >= self.cfg.partial_min_ms
                    and (total_ms - self._last_partial_ms) >= self.cfg.partial_interval_ms
                ):
                    self._last_partial_ms = total_ms
                    prefix = self._prefix if total_ms < 384 else self._prefix[-3 * self._window_bytes:]
                    events.append(VADEvent("speech_partial", prefix + bytes(self._utterance), total_ms, prob))
            else:
                self._silence_ms += self._window_ms
                if self._silence_ms >= self.cfg.hangover_ms:
                    full = bytes(self._utterance)
                    self._in_speech = False
                    self._voiced_ms = 0.0
                    self._silence_ms = 0.0
                    self._last_partial_ms = 0.0
                    self._pre_roll.clear()
                    self._utterance.clear()
                    if self._scorer is not None:
                        self._scorer.reset_states()
                    events.append(VADEvent("speech_end", full, total_ms, prob))
        return events

    def flush(self) -> list[VADEvent]:
        if not self._in_speech or not self._utterance:
            self.reset()
            return []
        if self._pending:
            self._utterance.extend(self._pending)
        full = bytes(self._utterance)
        total_ms = len(full) / self._bytes_per_ms
        self.reset()
        return [VADEvent("speech_end", full, total_ms)]


def make_vad(cfg: VADConfig | None = None) -> StreamingVAD:
    c = cfg or VADConfig()
    b = c.backend.strip().lower()
    if b == "energy":
        return EnergyVAD(c)
    if b == "silero":
        try:
            return SileroVAD(c)
        except Exception as exc:
            # A missing `silero-vad` package / model file must not stop the brain from starting
            # (it used to crash every fresh Windows/Linux source install, whose config says "silero").
            print(
                f"[Ariel] WARNING: Silero VAD unavailable ({exc}); using the built-in energy VAD instead. "
                "Voice detection is less robust to background noise. To restore Silero run: "
                "pip install --no-deps silero-vad",
                file=sys.stderr,
                flush=True,
            )
            return EnergyVAD(c)
    if b == "auto":
        try:
            return SileroVAD(c)
        except Exception:
            return EnergyVAD(c)
    raise ValueError(f"unknown VAD backend: {c.backend!r}")
