# Modified for Ariel in 2026; the original is MiniSkydive (MiG-NJU), Apache-2.0. See NOTICE.
"""Everything that can be set: defaults, then config.toml, then the environment (what the app remembers from its settings)."""
from __future__ import annotations

import json
import os
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SUPPORT = Path.home() / "Library" / "Application Support" / "Skydive-Agent"
LOG = Path.home() / "Library" / "Logs" / "Skydive-Agent" / "brain.log"  # as the app opens it (BrainLauncher.swift)
LOOPBACK = ("127.0.0.1", "localhost", "::1")

_UNICODE_DASH = re.compile(r"[\u2010-\u2015\u2212\ufe58\ufe63\uff0d]")
_NOT_ASCII = re.compile(r"[^\x21-\x7e]+")


def clean(raw: str | None) -> str:
    """An address, a model name or a key as it was pasted: without spaces, invisible marks and the punctuation of input methods."""
    return _NOT_ASCII.sub("", _UNICODE_DASH.sub("-", raw or "").replace("：", ":").replace("／", "/"))


class _Keyed:
    """A key that was typed into the settings counts before one in the environment; one that was cleared there stays cleared."""
    api_key_env: str
    api_key_value: str
    api_key_cleared: bool
    _ENV: tuple[str, ...] = ()

    def api_key(self) -> str | None:
        if self.api_key_cleared:
            return None
        return next((k for k in (clean(self.api_key_value), *(clean(os.environ.get(e)) for e in (self.api_key_env, *self._ENV))) if k), None)

    def set_key(self, value: str) -> None:
        self.api_key_value = clean(value)
        self.api_key_cleared = not self.api_key_value


@dataclass
class ServerConfig:
    host: str = "127.0.0.1"
    port: int = 8790
    # Other names (besides localhost and IP addresses) and web pages that may use the local API: none.
    allowed_hosts: list[str] = field(default_factory=list)
    allowed_origins: list[str] = field(default_factory=list)


@dataclass
class LLMConfig(_Keyed):
    dialect: str = "qwen4"  # "claude" = Anthropic's own API; "qwen4" = a Qwen behind an OpenAI-style server; anything else = a plain OpenAI-style one
    base_url: str = "http://127.0.0.1:8000/v1"
    model: str = ""
    start_command: str = ""  # starts the server at base_url when it is on this Mac and nobody answers there
    own_server: str = ""     # the address of a server of the user's that is not on this Mac: half sentences may go there, too
    api_key_env: str = "SKYDIVE_API_TOKEN"
    api_key_value: str = ""
    api_key_cleared: bool = False

    @property
    def claude(self) -> bool:
        return self.dialect.strip().lower() == "claude"

    def api_key(self) -> str | None:
        if (key := super().api_key()) or self.api_key_cleared or not self.base_url.startswith("http://127.0.0.1:8000"):
            return key
        for place in ("oMLX/state/settings.json", ".omlx/settings.json"):  # the local server's own key is read in place, never copied
            try:
                return json.loads((Path.home() / place).read_text())["auth"]["api_key"]
            except (OSError, KeyError, ValueError, TypeError):
                continue
        return None


@dataclass
class ContextConfig:
    runs_dir: str = "runs"
    desktop_memory_id: str = "desktop"
    # Old screenshots go when one of these is passed (0 = no such limit); the newest `min_keep` always stay.
    frame_retention_max_files: int = 4000
    frame_retention_max_bytes: int = 209715200
    frame_retention_max_age_hours: float = 24.0
    frame_retention_min_keep: int = 64
    keep_text_days: float = 7.0  # what was said and done (history.txt) and the log; 0 = for ever


@dataclass
class VADConfig:
    backend: str = "silero"  # silero | auto | energy
    sample_rate: int = 16000
    speech_dbfs: float = -50.0
    silero_threshold: float = 0.5
    silero_model_path: str = ""
    start_ms: int = 90
    hangover_ms: int = 300
    partial_min_ms: int = 96
    partial_interval_ms: int = 32


@dataclass
class ASRConfig(_Keyed):
    mode: str = "local"  # local (a model on this Mac) | http (an OpenAI-style service)
    local_profile: str = "sensevoice-small"
    endpoint: str = "https://api.siliconflow.cn/v1/audio/transcriptions"
    model: str = "FunAudioLLM/SenseVoiceSmall"
    local_model_dir: str = ""
    api_key_env: str = "SKYDIVE_ASR_TOKEN"
    api_key_value: str = ""
    api_key_cleared: bool = False
    language: str = ""
    final_python: str = ""  # Python with mlx-audio, and the Qwen3-ASR folder, for a second listen to finished sentences
    final_model: str = ""
    timeout_s: float = 15.0
    _ENV = ("SKYDIVE_ASR_API_KEY",)


@dataclass
class TTSConfig(_Keyed):
    enabled: bool = False
    mode: str = "native"  # native = the Mac's own voice | http = an OpenAI-style /v1/audio/speech
    endpoint: str = ""
    model: str = ""
    voice: str = ""
    rate: float = 1.0
    api_key_env: str = "SKYDIVE_TTS_TOKEN"
    api_key_value: str = ""
    api_key_cleared: bool = False
    timeout_s: float = 15.0
    _ENV = ("SKYDIVE_TTS_API_KEY",)


@dataclass
class VoiceIDConfig:
    """Only the user's voice counts (audio/voice_id.py). Relative paths start at the config file."""
    model: str = ""
    me: str = ""


@dataclass
class AgentConfig:
    think_ahead: bool = True  # look and think while the user is still speaking; nothing is done before they are done
    display_target: str = "auto"  # "auto" (where the pointer is) or the number of a display
    dry_run: bool = False
    virtual_cursor: bool = True
    active_stream_min_interval_s: float = 0.0
    active_stream_min_change_ratio: float = 0.004  # the same threshold as in the app, or a small change is sent but wakes nobody
    watch_max_edge: int = 1920
    jpeg_quality: int = 80


@dataclass
class AppConfig:
    server: ServerConfig = field(default_factory=ServerConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    context: ContextConfig = field(default_factory=ContextConfig)
    vad: VADConfig = field(default_factory=VADConfig)
    asr: ASRConfig = field(default_factory=ASRConfig)
    tts: TTSConfig = field(default_factory=TTSConfig)
    agent: AgentConfig = field(default_factory=AgentConfig)
    voice_id: VoiceIDConfig = field(default_factory=VoiceIDConfig)


def _yes(v: str) -> bool:
    return v.strip().lower() in ("1", "true", "yes", "on")


# The names under which the app passes on what has been changed in its settings (BrainSettings.swift). The model that thinks is not
# among them: it stands in config.toml, where the menu and scripts/switch_brain.sh change it, and in one place only.
_ENVIRONMENT: tuple[tuple[str, str, str, Any], ...] = (
    ("SKYDIVE_ASR_MODE", "asr", "mode", str), ("SKYDIVE_ASR_PROFILE", "asr", "local_profile", str.lower), ("SKYDIVE_LOCAL_ASR_DIR", "asr", "local_model_dir", str),
    ("SKYDIVE_ASR_URL", "asr", "endpoint", str), ("SKYDIVE_ASR_MODEL", "asr", "model", str),
    ("SKYDIVE_TTS_ENABLED", "tts", "enabled", _yes), ("SKYDIVE_TTS_MODE", "tts", "mode", str.lower), ("SKYDIVE_TTS_URL", "tts", "endpoint", str),
    ("SKYDIVE_TTS_MODEL", "tts", "model", str), ("SKYDIVE_TTS_VOICE", "tts", "voice", str),
    ("SKYDIVE_DISPLAY_TARGET", "agent", "display_target", str), ("SKYDIVE_VIRTUAL_CURSOR", "agent", "virtual_cursor", _yes),
)


def _local_env(path: Path) -> None:
    """`.env.local` beside the config file, which git does not see: only what is not set already."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for line in lines:
        key, eq, val = line.strip().removeprefix("export ").partition("=")
        key, val = key.strip(), val.strip()
        if eq and key and not key.startswith("#"):
            os.environ.setdefault(key, val[1:-1] if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'" else val)


def load_config(path: str | Path | None = None) -> AppConfig:
    cfg = AppConfig()
    home = SUPPORT
    if path is not None:
        p = Path(path).expanduser().resolve()
        home = p.parent
        _local_env(home / ".env.local")
        with p.open("rb") as fh:
            raw = tomllib.load(fh)
        for name, values in raw.items():  # a key that is no longer known is passed over: an older file still works
            section = getattr(cfg, name, None)
            for k, v in values.items() if section is not None and isinstance(values, dict) else ():
                if hasattr(section, k):
                    setattr(section, k, v)
        for key in ("model", "me"):
            if v := getattr(cfg.voice_id, key):
                setattr(cfg.voice_id, key, str(home / Path(v).expanduser()))
    runs = Path(cfg.context.runs_dir).expanduser()
    cfg.context.runs_dir = str(runs if runs.is_absolute() else (home if os.access(home, os.W_OK) else SUPPORT) / runs)
    for env, section, attr, read in _ENVIRONMENT:
        if v := os.environ.get(env, "").strip():
            setattr(getattr(cfg, section), attr, read(v))
    return cfg
