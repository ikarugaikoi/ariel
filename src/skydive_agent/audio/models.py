"""The speech models that run on this Mac: which there are, where they lie, and fetching them."""
from __future__ import annotations

import threading
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..config import SUPPORT, ASRConfig


@dataclass(frozen=True)
class Profile:
    title: str
    kind: str      # how sherpa-onnx loads it
    folder: str
    repo: str      # on Hugging Face
    megabytes: int
    files: tuple[str, ...]
    about: str


PROFILES = {
    "sensevoice-small": Profile("SenseVoice-Small int8 (Fast, Multilingual)", "sense_voice", "sensevoice", "sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17", 228,
                                ("tokens.txt", "model.int8.onnx"), "About 20 ms for what was said so far, in Chinese, English, Japanese, Korean and Cantonese."),
    "paraformer-zh": Profile("Paraformer-zh-en int8 (Chinese and English)", "paraformer", "paraformer-zh", "sherpa-onnx-paraformer-zh-2024-03-09", 217,
                             ("tokens.txt", "model.int8.onnx"), "Better at Mandarin and at Chinese mixed with English, and with noise in the room."),
    "whisper-small": Profile("Whisper-Small int8 (99 Languages)", "whisper", "whisper-small", "sherpa-onnx-whisper-small", 357,
                             ("small-tokens.txt", "small-encoder.int8.onnx", "small-decoder.int8.onnx"), "Better at English technical words."),
}
DEFAULT = "sensevoice-small"
_HOSTS = ("https://hf-mirror.com", "https://huggingface.co")


@dataclass
class _Fetching:
    lock: threading.Lock = field(default_factory=threading.Lock)
    going: bool = False
    share: float = 0.0
    error: str = ""


_fetching = {name: _Fetching() for name in PROFILES}


def known(profile: str | None) -> str:
    name = (profile or DEFAULT).strip().lower()
    return name if name in PROFILES else DEFAULT


def _complete(folder: Path, files: tuple[str, ...]) -> bool:
    return all((folder / f).is_file() and (folder / f).stat().st_size > 0 for f in files)


def folder_of(profile: str, configured: str = "") -> Path:
    """Where it lies, or where it is to be put. `configured`: the folder of all models, or of this one."""
    p = PROFILES[profile]
    given = Path(configured).expanduser() if configured else None
    places = [*([given / p.folder, given.parent / p.folder, given] if given else []), SUPPORT / "models" / p.folder]
    return next((d for d in places if _complete(d, p.files)), places[0])


def fetch(profile: str, configured: str = "") -> Path:
    """The folder with all its files; what is missing is downloaded."""
    p, state, folder = PROFILES[profile], _fetching[profile], folder_of(profile, configured)
    with state.lock:
        missing = [f for f in p.files if not _complete(folder, (f,))]
        if not missing:
            return folder
        folder.mkdir(parents=True, exist_ok=True)
        state.going, state.share, state.error = True, 0.0, ""
        try:
            for n, name in enumerate(missing):
                _fetch(p, name, folder / name, lambda share, n=n: setattr(state, "share", (n + share) / len(missing)))
        except Exception as exc:
            state.error = str(exc)[:200]
            raise
        finally:
            state.going = False
        return folder


def _fetch(p: Profile, name: str, to: Path, told: Any) -> None:
    part, error = to.with_name(f".{name}.part"), None
    for turn in range(3):
        for host in _HOSTS:
            url = f"{host}/csukuangfj/{p.repo}/resolve/main/{name}"
            try:
                print(f"[ASR] Downloading {p.folder}/{name} ...", flush=True)
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=25) as res, part.open("wb") as out:
                    whole, done = int(res.headers.get("Content-Length") or 0), 0
                    while chunk := res.read(256 * 1024):
                        out.write(chunk)
                        done += len(chunk)
                        told(min(1.0, done / whole) if whole else 0.0)
                if whole and done != whole:
                    raise OSError(f"only {done} of {whole} bytes came")
                part.replace(to)
                return
            except Exception as exc:
                error = exc
                part.unlink(missing_ok=True)
        time.sleep(0.5 * (turn + 1))
    raise RuntimeError(f"Failed to download {p.folder}/{name}: {error}") from error


def listed(cfg: ASRConfig) -> list[dict[str, Any]]:
    """For the settings of the app."""
    out = []
    for name, p in PROFILES.items():
        here, state = _complete(folder_of(name, cfg.local_model_dir), p.files), _fetching[name]
        out.append({"id": name, "title": p.title, "description": p.about, "approx_mb": p.megabytes, "installed": here, "active": cfg.mode == "local" and known(cfg.local_profile) == name,
                    "downloading": state.going, "progress": 1.0 if here else state.share, "error": state.error})
    return out
