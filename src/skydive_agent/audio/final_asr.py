"""A second, better listen to finished sentences.

SenseVoice stays for the live text and decides whether anybody spoke at all; Qwen3-ASR then writes the sentence.
It gets names such as "Claude Code" or "pull request" right, but invents words on noise, so it never decides alone.
"""
from __future__ import annotations

import asyncio
import json
import re
import time
from pathlib import Path
from typing import Any

from ..local_words import hotwords

_WORKER = Path(__file__).with_name("qwen_worker.py")


def choose(quick: str, better: str) -> str:
    """Take the better text unless it clearly ran away from what the quick model heard."""
    better = re.sub(r"[“”《》]", "", better).strip()
    if re.search(r"[\u3040-\u9fff]", quick) and not re.search(r"[\u3040-\u9fff]", better):
        return quick  # it translated: "点一下 Resources" came back as "Click Resources."
    a, b = len(re.sub(r"\W", "", quick)), len(re.sub(r"\W", "", better))
    return better if b and a / 3 - 2 <= b <= a * 2.5 + 6 else quick


class FinalASR:
    """The better recogniser, in a process of its own. One question at a time, and every question gets its answer read, also when
    nobody wants it any more: the next one would get it."""
    TRIES, AGAIN_S = 3, 60.0

    def __init__(self, python: Path, model: Path) -> None:
        self.python, self.model = python, model
        self.failures = 0
        self._proc: asyncio.subprocess.Process | None = None
        self._ready = False
        self._lock = asyncio.Lock()
        self._jobs: set[asyncio.Task[Any]] = set()

    @property
    def given_up(self) -> bool:
        """It does not come up: the quick one alone has to do, rather than that nobody is heard at all."""
        return self.failures >= self.TRIES

    def _job(self, coro: Any) -> asyncio.Task[Any]:
        task = asyncio.create_task(coro)
        self._jobs.add(task)
        task.add_done_callback(self._jobs.discard)
        return task

    def start(self) -> None:
        self._job(self._start())

    async def _start(self) -> None:
        """Load in the background. After three failures only once a minute."""
        while True:
            if self.given_up:
                await asyncio.sleep(self.AGAIN_S)
            try:
                async with self._lock:
                    self._proc = await asyncio.create_subprocess_exec(
                        str(self.python), "-B", str(_WORKER), str(self.model),
                        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
                    line = await asyncio.wait_for(self._proc.stdout.readline(), 60)
                    self._ready = bool(line) and json.loads(line).get("ready") is True
            except Exception as exc:
                print(f"[ASR] Qwen3-ASR: {type(exc).__name__}: {exc}", flush=True)
            if self._ready:
                print("[ASR] Qwen3-ASR ready", flush=True)
                self.failures = 0
                return
            await self._broken("did not start")

    async def _broken(self, why: str) -> None:
        self._ready, self.failures = False, self.failures + 1
        print(f"[ASR] Qwen3-ASR {why} ({self.failures})" + (", the quick recogniser goes on alone" if self.failures == self.TRIES else ""), flush=True)
        if self._proc is not None and self._proc.returncode is None:
            self._proc.kill()
            await self._proc.wait()

    async def request(self, pcm: bytes, *, proposal: bool = False, draft: list[int] | None = None) -> dict[str, Any]:
        """{} while it is not ready. `proposal`: only if it has nothing else to do."""
        if not self._ready or proposal and self._lock.locked():
            return {}
        return await asyncio.shield(self._job(self._ask(pcm, {"op": "draft"} if proposal else {"draft": draft} if draft else {})))

    async def _ask(self, pcm: bytes, how: dict[str, Any]) -> dict[str, Any]:
        queued = time.monotonic()
        async with self._lock:
            if not self._ready:
                return {}
            start, proc = time.monotonic(), self._proc
            try:
                async with asyncio.timeout(1.5 + len(pcm) / 32000 * 0.15):  # both: one that is stuck does not read either, and everybody would wait for ever
                    proc.stdin.write(json.dumps({"bytes": len(pcm), "hotwords": hotwords(), **how}).encode() + b"\n" + pcm)
                    await proc.stdin.drain()
                    line = await proc.stdout.readline()
                answer = json.loads(line) if line else {"error": "it has ended"}
                if "error" in answer or not isinstance(answer.get("text"), str):
                    raise ValueError(str(answer.get("error"))[:100])
            except Exception as exc:
                await self._broken(f"failed: {type(exc).__name__}: {exc}")
                self.start()
                return {}
            self.failures = 0
            print(f"[ASR timing] op={how.get('op') or ('verify' if how else 'full')} queue={(start - queued) * 1000:.0f}ms worker={(time.monotonic() - start) * 1000:.0f}ms "
                  f"tokens={len(answer.get('tokens', []))} accepted={answer.get('accepted', 0)} prefill={answer.get('prefill_ms', '-')} decode={answer.get('decode_ms', '-')}", flush=True)
            return answer

    async def aclose(self) -> None:
        self._ready = False
        for task in list(self._jobs):
            task.cancel()
        if self._proc is not None and self._proc.returncode is None:
            self._proc.stdin.close()  # it ends by itself then
            try:
                await asyncio.wait_for(self._proc.wait(), 2)
            except TimeoutError:
                self._proc.kill()
