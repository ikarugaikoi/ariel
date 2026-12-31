"""What the tests put in place of the Mac, the model and the user."""
import asyncio
import io
import re
import time

from PIL import Image

from skydive_agent.actions.executor import Executor
from skydive_agent.agent.brain import Turn
from skydive_agent.agent.free import FreeAgent
from skydive_agent.agent.history import HistoryStore
from skydive_agent.agent.runtime import Runtime
from skydive_agent.config import LLMConfig, load_config
from skydive_agent.llm.client import LLM
from skydive_agent.types import ActionResult, ScreenFrame

REAL = {}  # what conftest.py puts out of reach, for the tests that look at that very thing
BUTTON = {"role": "AXButton", "owner": "com.apple.Safari", "app": "com.apple.Safari"}
BOX = {"focus_role": "AXTextArea", "draft": "我到了", "app": "jp.naver.line.mac"}


def picture(shade: int, size=(320, 180)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, (shade,) * 3).save(out, "JPEG")
    return out.getvalue()


def frame(shade=1, size=(1920, 1080), **more) -> ScreenFrame:
    return ScreenFrame(picture(shade, size), *size, **more)


def ok(cmd, **more) -> ActionResult:
    return ActionResult(cmd, **{"ok": True, "elapsed_ms": 1.0, **more})


class Doing(Executor):
    """Hands that only do what the test says: `act(cmd, frame)` gives the result."""

    def __init__(self, act):
        self.act = act

    async def execute(self, cmd, frame):
        return await self.act(cmd, frame)


def runtime(tmp_path, act=None, llm=None, executor=None):
    """(a conversation with a picture of the screen, what was done in it)"""
    done = []

    async def plain(cmd, frame):
        done.append(cmd.raw)
        return ok(cmd)
    cfg = load_config("config.toml")
    cfg.context.runs_dir, cfg.llm = str(tmp_path), LLMConfig(model="m")
    rt = Runtime(cfg, llm=llm or LLM(cfg.llm), executor=executor or Doing(act or plain), history=HistoryStore(tmp_path, "t"))
    rt.eyes.latest = frame()
    return rt, done


class Script:
    """A model that says what it was told to say, and remembers what it was shown."""
    claude, size, edge, model = False, 0, 0, "m"

    def __init__(self, *replies):
        self.replies, self.seen = list(replies), []

    def to_thousand(self, x, y, size):
        return (x / size[0] * 1000, y / size[1] * 1000) if self.claude else (x, y)

    def trouble(self, exc):
        return "本地模型没有回应。"

    async def ask(self, turns):
        self.size = 1000 * len(turns)
        self.seen.append([Turn(t.role, t.text, t.image, t.size, list(t.calls), list(t.results)) for t in turns])
        said = self.replies.pop(0)
        return said if isinstance(said, Turn) else Turn("assistant", said) if isinstance(said, str) else Turn("assistant", calls=[{"id": f"c{len(self.seen)}{n}", "name": name, "args": args} for n, (name, args) in enumerate(said)])

    async def locate(self, image, what, x, y):
        return []

    async def told_to_send(self, said):
        """What the real one understands is measured elsewhere (test_sending.py says how); here the word at the end will do."""
        return bool(re.search(r"(?:发(?:吧|送|出去)|发给\S+|enter|回车|发)[。，]?$", said)) and not re.search(r"别|不|说\S*发$", said)


def agent(tmp_path, monkeypatch, *replies, execute=None):
    """(a conversation with this model, what was done in it)"""
    rt, done = runtime(tmp_path, execute)
    monkeypatch.setattr(FreeAgent, "_state", lambda self: "光标在一个输入框里，框是空的。")

    async def nothing(goal):
        return None
    monkeypatch.setattr(rt, "_quick", nothing)
    me = rt.free
    me.brain = Script(*replies)
    return me, done


async def tell(me, said, source="voice"):
    """The user says it; what came of it."""
    return await me.rt._work(said, source)


async def until(so, seconds=3):
    end = time.monotonic() + seconds
    while not so() and time.monotonic() < end:
        await asyncio.sleep(.01)
    assert so()
