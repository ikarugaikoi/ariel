"""with_brain.py [arguments for swift test]: the real brain and the real app talk to each other (RealBrainTests.swift).

The model, the ear, the mouse and the screen are made up, and nothing of this Mac is touched. Run it with the project's Python.
"""
import asyncio
import os
import socket
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "src")]
for name in [n for n in os.environ if n.startswith("SKYDIVE_")]:
    del os.environ[name]

import uvicorn  # noqa: E402

from skydive_agent.actions import hands, mac, media, screens  # noqa: E402
from skydive_agent.agent.runtime import Runtime  # noqa: E402
from skydive_agent.api.server import create_app  # noqa: E402
from skydive_agent.audio.asr import MockASR  # noqa: E402
from skydive_agent.config import LLMConfig, load_config  # noqa: E402

hands.watch = lambda on_escape=None: False
screens.displays = lambda: {1: (0, 0, 1920, 1080)}
screens.bounds = lambda frame: (0.0, -1000.0, 2000.0, 1000.0)
mac.pointer_position = lambda: (0.0, 0.0)
media._ask = lambda *words: None


async def until(so, what, seconds=5):
    end = asyncio.get_running_loop().time() + seconds
    while not so():
        assert asyncio.get_running_loop().time() < end, f"never came: {what}"
        await asyncio.sleep(0.01)


async def ours(brain):
    """The brain's half of RealBrainTests.session()."""
    await until(lambda: brain.sessions, "the app", 60)
    s = next(iter(brain.sessions.values()))
    await until(lambda: s.live_on and s.capabilities, "session.create")
    assert "virtual_cursor" in s.capabilities and not s.hands.off
    await asyncio.sleep(0.3)
    await s.hands.pointing("click", screens.point(500, 500, None))
    assert await s.hands.send("click", {"x": 500, "y": 500}, None, {}) is None
    assert await s.hands.send("hotkey", {"keys": ["cmd", "+"]}, None, {}) is None
    assert await s.hands.send("type", {"text": "好😀"}, None, {}) is None
    assert "nonsense" in await s.hands.send("press", {"keys": ["nonsense"]}, None, {})
    began = asyncio.get_running_loop().time()
    assert await s._picture_now() is None and asyncio.get_running_loop().time() - began < 0.8  # said, not waited for
    await s.say("可以吗？", ask=True)
    await s.say("关掉控制")
    await until(lambda: s.hands.off, "control.set off")
    assert await s.command({"do": "click", "x": 1, "y": 1}) is not None
    await s.say("打开控制")
    await until(lambda: not s.hands.off, "control.set on")
    assert await s.command({"do": "click", "x": 1, "y": 1}) is None
    await s.say("听写")
    await until(lambda: s.dictation.on and s.dictation.app == "com.example.app", "dictation.set on")
    await s.say("听写完了")
    await until(lambda: not s.dictation.on, "dictation.set off")
    going = asyncio.Event()

    async def forever(self, goal, source):
        going.set()
        await asyncio.sleep(60)
    Runtime._work = forever
    await s.say("打字")
    await asyncio.wait_for(going.wait(), 5)
    await s.say("停")
    await until(lambda: s.runtime.is_idle, "computer.input.nack")
    await s.say("闭麦")
    await until(lambda: not s.live_on, "live.stop")
    await asyncio.sleep(0.2)
    await s.say("完")
    await until(lambda: not brain.sessions, "the end")


async def main():
    cfg = load_config(HERE.parents[1] / "config.toml")
    cfg.llm = LLMConfig(dialect="qwen4", base_url="http://127.0.0.1:8000/v1", model="Qwen4-35B-A3B-GSQ-RCO-IQ3_S")  # nobody is asked anything
    cfg.voice_id.model = cfg.voice_id.me = ""
    with tempfile.TemporaryDirectory() as runs, socket.socket() as sock:
        cfg.context.runs_dir = runs
        sock.bind(("127.0.0.1", 0))
        app = create_app(cfg, asr=MockASR(""))
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        serving = asyncio.create_task(server.serve([sock]))
        await until(lambda: server.started, "the server")
        env = {**os.environ, "ARIEL_TEST_BRAIN": f"http://127.0.0.1:{sock.getsockname()[1]}"}
        swift = await asyncio.create_subprocess_exec("swift", "test", *sys.argv[1:], "--filter", "RealBrainTests", cwd=HERE.parent, env=env)
        half = asyncio.create_task(ours(app.state.brain))
        code = await swift.wait()
        try:
            await asyncio.wait_for(half, 10)
        except BaseException as exc:
            print(f"the brain's half failed: {type(exc).__name__}: {exc}")
            code = code or 1
        server.should_exit = True
        await serving
    print("the brain and the app understand each other" if code == 0 else "they do not understand each other")
    return code


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
