"""What Ariel asks the model: the same words and the same tools, whichever model is chosen."""
from __future__ import annotations

import asyncio
import base64
import copy
import io
import json
import os
import re
import time
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

import httpx
from PIL import Image

from ..actions import commands
from ..config import LLMConfig
from ..llm import claude
from ..llm.client import LLM, host_of, of_the_user, on_this_mac, payload, words
from ..sending import QUESTION

SYSTEM = """你是 Ariel，用户这台 Mac 上的语音助手：听他说话，看着屏幕，替他操作电脑。
- 用户的话由语音识别得来，会有听错的字、口头语、重复和半截话。结合前面聊的和屏幕上的，按他真正的意思来。没头没尾的一句，多半接着上一件事：刚打开或建好的东西，就是他要写、要改的地方。
- 怎么做由你自己决定：该点哪儿、先做什么后做什么、要不要先看一眼。用工具去做，别只说要做。
- 替他给别人（人，或者 Claude、Codex 这类 AI）传话时，框里写的是对方会读到的话：对方不知道你和用户刚才说了什么，也不知道“他”是谁。用户没说明的“他”：前面聊到过谁的事，这句话接得上谁，就是谁（比如答应去，就是回邀请他的那个人），哪怕那个人现在不在屏幕上；没聊到过别人，就是最前面那个对话里的对方，别去别的应用里找。用户对你说话时，“你”多半是你 Ariel，“我”是他自己，“他”是对方。对方读到的“你”只会当成他自己，所以写之前先想清楚每个“你”说的是谁：说的是你，就写“Ariel”（“问他你的图标好不好看”写成“Ariel 的图标好不好看？”，“让他看看你为什么这么慢”写成“看看 Ariel 为什么这么慢”）；说的是对方，才写“你”（“跟他说你别等我了”写成“你别等我了”）。不要把用户交代你的话原样贴进去。他的意思要传全，几件事都要写到，别替他加内容；他要问的事就原样问过去，你别自己回答。对方在那个对话里说的是别的语言，就用对方的语言写。
- 替他写的话，写好就放在框里，不要发，告诉他写好了、还没发：他要先看一眼，可能要改。他说了“发”才发：要么这句话里就带着（“问他几点来，发送”“发给小王，说我到了”），要么看过以后说“发吧”“可以，发”。只说去问谁、告诉谁、跟谁说、帮我回一句，都不算让你发。他要改措辞，就在框里改好，还是放着。他说了发、但要发给真人（邮件、LINE 这些），而收件人是你推断出来的（他没说名字，也不是最前面那个对话），就先写好，报出名字问一句“发给某某，对吧？”。没发的留在原处等他下一句，不用替他存草稿或关窗口。
- 打字不用先单独点输入框：type 可以带上框的位置，写完要发送或提交就加 enter，一步做完。接下来几步都很确定、中间不用看结果的，也一次把几个工具调用都给出来，会快很多。
- 每一步之后你会看到 macOS 报告的真实结果和新的截图。以它们为准：没成功就换个办法，成功了就别重复。输入框里有没有光标、写着什么，看文字报告，截图上不一定看得出来。
- 截图只是一屏。要说“没有”、要数数、要讲整篇之前，先往下滚看完。
- 截图可能比实际慢一点。刚点过的开关、播放键，别因为图标没变就再点一次。报告会说实际点到的是什么、开关现在是开是关：点对了就算成了；点错了，照截图重新找位置。
- 除了给说外语的人传话，要写的东西都用用户说的语言和字眼，别因为界面或别的内容是日文就翻译。
- 提醒他做什么，记到提醒事项（リマインダー）；有钟点的安排，记到日历。
- 改字、删字、切窗口、移到废纸篓这些能撤回的事直接做，别问；弄错了就用 undo 退回去。他要求的整件事一口气做完，别做一步问一步。
- 麦克风一直开着，听到的不一定是对你说的：他在跟别人讲话、自言自语、感叹，或者是视频里的声音。单独一个词、半句话，跟前面聊的和屏幕上的都接不上的，也是，别去问他什么意思。那种话什么都别做，只回一个 …。话里有“你”、是在问你的，要答
- 用他说话的语言回答（他说中文就全用中文）。做完了，用一句很短的口语告诉他；他问什么就答什么。拿不准他的意思、而且做错了不好挽回时，才问他。"""

# Right behind what the user said, where it is heeded: of 30 messages about Ariel ("让他看看你为什么老听错") 2 were right without it, 18 with it.
PASS_ON = """
（要是让你转告别人，先想好再写：对方没听见这句话，看到“你”只会当成他自己，看到“我”只会当成用户。说到你自己的地方，都写“Ariel”。例：“跟他说你老漏字，让他看看”→“Ariel 老漏字，你看看”；“跟他说你别等我”→“你别等我”。）"""

_POINT = {"x": {"type": "number", "description": "横坐标"}, "y": {"type": "number", "description": "纵坐标"}}


_WORDS = {"after": {"type": "string", "description": "放在这几个字的后面。照抄框里现有的字，只写用户说的那几个，别多带后面的"}, "before": {"type": "string", "description": "放在这几个字的前面。照抄框里现有的字，只写用户说的那几个"},
          "nth": {"type": "integer", "description": "这几个字在框里不止一处时，是第几处；-1 是最后一处"}}


def _tool(name: str, what: str, needs: dict[str, Any] | None = None, may: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"name": name, "description": what, "parameters": {"type": "object", "properties": {**(needs or {}), **(may or {})}, "required": list(needs or {})}}


TOOLS = [
    _tool("click", "点屏幕上的一个东西", {**_POINT, "what": {"type": "string", "description": "点的是什么，写它上面的字或样子"}},
          {"button": {"type": "string", "enum": ["left", "right"]}, "times": {"type": "integer", "description": "连点几下，每下是单独的一次点击。默认 1"}, "double": {"type": "boolean", "description": "双击"},
           "with": {"type": "string", "enum": ["cmd", "shift"], "description": "按住这个键再点。要同时选中几个文件：第一个直接点，后面的都用 cmd"}}),
    _tool("type", "把文字打进输入框。给了 x、y 就先点那个框，不给就打在光标所在的框里。要插在原来的字中间，用 after 或 before 说是哪几个字", {"text": {"type": "string", "description": "要写进去的字。用户说中文就写中文，照他的字眼，不要因为界面是日文就翻译；只有收信的人用别的语言时才用那种语言；搜索时用那里的内容会有的写法（日文的内容就搜日文）。要另起一行，就以换行开头"}}, {**_POINT, "into": {"type": "string", "description": "点的是哪个框"}, "enter": {"type": "boolean", "description": "true：写完接着按回车（聊天框里就是发送，搜索框里就是搜索）。聊天框里，用户没说发就不要给"}, "replace": {"type": "boolean", "description": "true：先自动清空框里原来的字，再写这一段（重写、改词都用它，不用自己全选或按删除）；不给：接在原来的字后面"}, **_WORDS}),
    _tool("caret", "移动输入框里的光标，不打字。按文字找位置，每次都准", {}, {**_WORDS, "to": {"type": "string", "enum": ["start", "end"], "description": "放到所有字的最前面或最后面"}, **_POINT}),
    _tool("key", "按键或快捷键，如 enter、escape、cmd+shift+t、pagedown。几个键依次按就用空格隔开，比如在计算器里：3 8 * 2 7 enter。改输入框里的字不要用它，用 type 的 replace；发送可以按 enter", {"keys": {"type": "string"}}, {"times": {"type": "integer"}}),
    _tool("undo", "撤销刚才在这个应用里做的改动（⌘Z）。打错、删错了就用它", may={"times": {"type": "integer"}}),
    _tool("scroll", "在某处滚动", {**_POINT, "direction": {"type": "string", "enum": ["up", "down", "left", "right"]}}, {"amount": {"type": "integer", "description": "像素，默认 600；滚到头用 20000"}}),
    _tool("drag", "按住一个东西，拖到另一个地方放开", {"what": {"type": "string", "description": "拖的是什么"}, "x1": {"type": "number"}, "y1": {"type": "number"}, "to": {"type": "string", "description": "放到什么上面"}, "x2": {"type": "number"}, "y2": {"type": "number"}}),
    _tool("open_app", "打开一个应用，或把它切到最前面", {"name": {"type": "string"}}),
    _tool("open_url", "在浏览器里打开网址", {"url": {"type": "string"}}),
    _tool("play_video", "让正在用的视频或音乐播放或暂停。直接告诉 macOS，比点播放键可靠", {"playing": {"type": "boolean"}}),
    _tool("volume", "调这台 Mac 的音量，直接告诉 macOS。三个里给一个", may={"to": {"type": "number", "description": "调到多少，0 到 100"}, "by": {"type": "number", "description": "大一点小一点：比如 12 或 -12"}, "mute": {"type": "boolean", "description": "静音或取消静音"}}),
    _tool("look_at_screen", "接了几块屏幕时，你自己转去看另一块；之后的截图和坐标都是那一块的。只是你在看，用户眼前什么都不变。他叫你切换桌面，说的不是这个，是 ctrl+left、ctrl+right 换的那种", {"which": {"type": "string", "enum": ["左边", "右边", "上面", "下面"]}}),
    _tool("wait", "等一会儿再看屏幕。知道自己在等什么，就用 until 说出来：会一直盯着屏幕，一出现马上回来，比估个秒数快得多，也不会等过头（等页面打开、等按钮能点、等颜色或字变了、等某件事跑完）。出现以后要立刻点的，把位置也一起给上，它一出现就点下去，不用再看一遍。要先点一下才会开始变的，那一下 click 和它一次一起给出来，中间就不会漏看",
          {"seconds": {"type": "number", "description": "等几秒；有 until 时是最多等几秒，给够，比如 30"}},
          {"until": {"type": "string", "description": "在等屏幕变成什么样子，写看得见的。还没见过的字别猜。比如“下载按钮亮了”"}, **_POINT, "what": {"type": "string", "description": "给了 x、y 时：到时候点的是什么"}}),
]


def tools() -> list[dict[str, Any]]:
    """And one more when the user has commands of his own: it is told what they do, not what they are. Of 60 questions about them
    ("Windows 开机要几分钟") 10 ran the command, before it said "现在就做" and what a question looks like; now 1 does."""
    mine = [c.does for c in commands.known()]
    return TOOLS if not mine else [*TOOLS, _tool(
        "run_command", "执行用户自己存好的一条命令。只在他叫你现在就做这件事的时候用，不管他用什么说法；别去屏幕上点，也别在终端里打。他只是问起（要多久、怎么弄、好了没有、为什么）、提到，或者那是要写给别人的话，都不要用",
        {"which": {"type": "string", "enum": mine, "description": "哪一条，照抄"}})]


@dataclass
class Turn:
    role: str                       # user, assistant, tool
    text: str = ""
    image: bytes | None = None
    size: tuple[int, int] = (1920, 1080)
    calls: list[dict[str, Any]] = field(default_factory=list)    # assistant: {id, name, args}
    results: list[tuple[str, str]] = field(default_factory=list)  # tool: (call id, what came of it)
    raw: Any = None                 # the provider's own form of an answer, kept while the same request goes on
    small: bytes | None = None      # the picture as the local model gets it


def _url(jpeg: bytes) -> dict[str, Any]:
    return {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()}}


def _source(jpeg: bytes) -> dict[str, Any]:
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(jpeg).decode()}}


def _jpeg(im: Image.Image, quality: int) -> bytes:
    out = io.BytesIO()
    im.save(out, "JPEG", quality=quality)
    return out.getvalue()


@lru_cache(maxsize=4)
def _shrunk(jpeg: bytes) -> bytes:
    im = Image.open(io.BytesIO(jpeg)).convert("RGB")
    im.thumbnail((960, 960), Image.BILINEAR)
    return _jpeg(im, 80)


def crop_around(jpeg: bytes, x: float, y: float, width: int = 960, height: int = 540) -> tuple[bytes, tuple[float, float, float, float]]:
    """A full-size piece of the screen around a point (0..1000), and where it lies (left, top, width, height in 0..1000)."""
    with Image.open(io.BytesIO(jpeg)) as im:
        w, h = min(width, im.width), min(height, im.height)
        left = max(0, min(im.width - w, round(x / 1000 * im.width - w / 2)))
        top = max(0, min(im.height - h, round(y / 1000 * im.height - h / 2)))
        piece = _jpeg(im.convert("RGB").crop((left, top, left + w, top + h)), 88)
        return piece, (left / im.width * 1000, top / im.height * 1000, w / im.width * 1000, h / im.height * 1000)


def parse_boxes(reply: str) -> list[tuple[int, int, int, int]]:
    found = (tuple(map(int, b)) for b in re.findall(r"\[\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\]", reply))
    return [b for b in found if 0 <= b[0] < b[2] <= 1000 and 0 <= b[1] < b[3] <= 1000]


class Brain:
    """One conversation's questions to the model that is chosen."""
    ROOM = {"off": (2000, 40), "low": (2500, 40), "high": (12000, 120), "xhigh": (24000, 240)}  # words it may write, seconds it may take: cut off in the middle of a thought it has no answer

    def __init__(self, llm: LLM):
        self.llm = llm
        self.thinks = os.environ.get("SKYDIVE_THINKS", "low")  # off, low, high, xhigh: the levels this model knows ("medium" is taken for high)
        self.keeps = os.environ.get("SKYDIVE_THOUGHTS", "1") != "0"
        self.brief = False  # the next answer without thinking: the last one had thought itself out of room
        self.edge = int(os.environ.get("SKYDIVE_LOOK_EDGE", "0"))  # how wide the picture of the whole screen is that the local model gets; 0 = as it is
        self.usage: list[dict[str, Any]] = []
        self.size = 0  # tokens it had to read for the last answer
        self._fixed: LLMConfig | None = None

    @property
    def cfg(self) -> LLMConfig:
        return self._fixed or self.llm.cfg

    @property
    def claude(self) -> bool:
        return self.cfg.claude

    @property
    def model(self) -> tuple[str, str, str]:
        return self.cfg.dialect.strip().lower(), self.cfg.base_url, self.cfg.model

    @property
    def at_home(self) -> bool:
        """It is the user's own: what it is told goes to nobody else and costs nothing."""
        return of_the_user(self.cfg)

    def aside(self) -> "Brain":
        """The same model for a thought that may come to nothing: what it read and how it was asked is not remembered."""
        other = copy.copy(self)
        other.brief, other.usage = False, []
        other._fixed = self.cfg  # if the user changes to a model elsewhere meanwhile, nothing of this goes there
        return other

    def trouble(self, exc: Exception) -> str:
        if self.claude:
            return claude.trouble(exc)
        if on_this_mac(self.cfg) or not isinstance(exc, (httpx.ConnectError, httpx.ConnectTimeout)):
            return "本地模型没有回应。" if self.at_home else "模型没有回应。"
        return "连不上家里的千问。" if self.at_home else f"连不上 {host_of(self.cfg)}。"

    def to_thousand(self, x: float, y: float, size: tuple[int, int]) -> tuple[float, float]:
        """Claude counts in pixels of the picture it was shown, the others from 0 to 1000 as Ariel does."""
        return (x / size[0] * 1000, y / size[1] * 1000) if self.claude else (x, y)

    async def ask(self, turns: list[Turn], only_read: bool = False) -> Turn:
        """`only_read`: no answer is wanted yet, the picture is read so that it need not be read later."""
        return await (self._claude(turns) if self.claude else self._local(turns, only_read))

    async def _claude(self, turns: list[Turn]) -> Turn:
        messages: list[dict[str, Any]] = []
        for t in turns:
            picture = [_source(t.image)] if t.image else []
            if t.role == "assistant":
                content = t.raw or [*([{"type": "text", "text": t.text}] if t.text else []), *({"type": "tool_use", "id": c["id"], "name": c["name"], "input": c["args"]} for c in t.calls)]
            elif t.role == "tool":
                content = [*({"type": "tool_result", "tool_use_id": i, "content": said} for i, said in t.results), *picture]
            else:
                content = [*picture, {"type": "text", "text": t.text}]
            messages.append({"role": "assistant" if t.role == "assistant" else "user", "content": content})
        messages[-1] = {**messages[-1], "content": [*messages[-1]["content"][:-1], {**messages[-1]["content"][-1], "cache_control": {"type": "ephemeral"}}]}
        reply = await claude.ask(
            model=self.cfg.model, max_tokens=4000, system=[{"type": "text", "text": SYSTEM + "\n- 坐标用截图的像素，左上角是 0,0。", "cache_control": {"type": "ephemeral"}}],
            tools=[{"name": t["name"], "description": t["description"], "input_schema": t["parameters"]} for t in tools()],
            messages=messages, thinking={"type": "adaptive"}, output_config={"effort": "low"})
        used = reply.usage
        self.size = (used.input_tokens or 0) + (used.cache_read_input_tokens or 0) + (used.cache_creation_input_tokens or 0)
        if reply.stop_reason == "refusal":
            return Turn("assistant", "这件事 Haiku 不肯做。")
        calls = [{"id": b.id, "name": b.name, "args": dict(b.input)} for b in reply.content if b.type == "tool_use"]
        return Turn("assistant", claude.text_of(reply), calls=calls, raw=reply.content)

    async def _local(self, turns: list[Turn], only_read: bool = False) -> Turn:
        messages: list[dict[str, Any]] = [{"role": "system", "content": SYSTEM + "\n- 坐标是 0 到 1000 的相对值：左上角 0,0，右下角 1000,1000。"}]
        for t in turns:
            picture = [_url(await self._overview(t))] if t.image else []
            if t.role == "assistant":
                # What it thought before goes back to it, as it was trained: without it every step began from nothing.
                messages.append({"role": "assistant", "content": t.text, **({"reasoning_content": t.raw} if isinstance(t.raw, str) and t.raw else {}), **({"tool_calls": [
                    {"id": c["id"], "type": "function", "function": {"name": c["name"], "arguments": json.dumps(c["args"], ensure_ascii=False)}} for c in t.calls]} if t.calls else {})})
            elif t.role == "tool":
                messages += [{"role": "tool", "tool_call_id": i, "content": said} for i, said in t.results]
                if picture:
                    messages.append({"role": "user", "content": [*picture, {"type": "text", "text": "（现在的屏幕）"}]})
            else:
                messages.append({"role": "user", "content": [*picture, {"type": "text", "text": t.text}]})
        cfg, level = self.cfg, "off" if self.brief else self.thinks
        most, longest = self.ROOM.get(level, (3000, 40))
        answer = await self.llm.chat(cfg, payload(cfg, messages, 1 if only_read else most, thinks=level, tools=[{"type": "function", "function": t} for t in tools()]), float(longest))
        said = answer["choices"][0]["message"]
        self.usage.append(answer.get("usage") or {})
        self.size = self.usage[-1].get("prompt_tokens") or 0
        calls = []
        for n, c in enumerate(said.get("tool_calls") or []):
            try:
                args = json.loads(c["function"]["arguments"] or "{}")
            except ValueError:
                args = {}
            calls.append({"id": c.get("id") or f"call_{time.time_ns()}_{n}", "name": c["function"]["name"], "args": args if isinstance(args, dict) else {}})
        thought = str(said.get("reasoning_content") or said.get("reasoning") or "").strip() if self.keeps else ""
        return Turn("assistant", words(said), calls=calls, raw=thought or None)

    async def _overview(self, t: Turn) -> bytes:
        """A smaller picture to find its way: a third less waiting. Where exactly to click is looked at in the full one."""
        if self.edge <= 0 or t.size[0] <= self.edge:
            return t.image
        if t.small is None:
            def shrink() -> bytes:
                im = Image.open(io.BytesIO(t.image)).convert("RGB")
                return _jpeg(im.resize((self.edge, round(im.height * self.edge / im.width)), Image.LANCZOS), 88)
            t.small = await asyncio.to_thread(shrink)
        return t.small

    async def glance(self, image: bytes, until: str, before: bytes | None = None, closely: bool = False) -> bool:
        """Is the screen as it was waited for? One word about two small pictures, without thinking: about 0.25 s. `before`: how it was
        when that was decided. In one picture alone nothing "turns from red to green", and nothing "is gone": 13 of 51 were missed so.
        `closely`: with a little thinking, in about 0.8 s. Then 51 of 53 are right, also when the words were guessed."""
        cfg, now = self.cfg, await asyncio.to_thread(_shrunk, image)
        was = await asyncio.to_thread(_shrunk, before) if before else None
        form, say = _source if cfg.claude else _url, lambda words: {"type": "text", "text": words}
        wait, end = f"我在等屏幕变成这样：“{until[:200]}”。", "还差一点、或者变的是别的东西，都算没等到。只回答“是”或“否”。"
        if closely:
            end = "我写的是猜的，字眼可能对不上，意思到了就算；还没完、只差一点、或者变的是别的东西，都算没等到。只回答“是”或“否”。"
        ask = [say(wait + "这是开始等的时候："), form(was), say("这是现在："), form(now), say(("比一比两张，" if closely else "") + "现在等到了吗？" + end)] if was else [form(now), say(wait + "现在等到了吗？只看这张截图。" + end)]
        if cfg.claude:
            # Left unsaid, Haiku thinks at its own "medium" first: 1.6 s instead of 0.8 for a look, and now and then no room for the answer.
            how = {"max_tokens": 4000, "thinking": {"type": "adaptive"}, "output_config": {"effort": "low"}} if closely else {"max_tokens": 10, "thinking": {"type": "disabled"}}
            said = claude.text_of(await claude.ask(model=cfg.model, messages=[{"role": "user", "content": ask}], **how))
        elif closely:
            said = words((await self.llm.chat(cfg, payload(cfg, [{"role": "user", "content": ask}], 1200, thinks="low"), 15.0))["choices"][0]["message"])
        else:
            said = await self.llm.short(cfg, [{"role": "user", "content": ask}], 3)
        return said.strip().lstrip("“\"「").startswith("是")

    async def told_to_send(self, said: str) -> bool:
        """Does this sentence order it to send now? Asked about nothing but the sentence, with a little thinking: that takes about 0.9 s
        and gets a quarter of "给妈妈发个微信说…" right that is wrong without. When nobody answers, no."""
        cfg, question = self.cfg, [{"role": "user", "content": QUESTION + said}]
        try:
            if cfg.claude:
                answer = await claude.say(cfg.model, question, 1000, 12.0)
            else:
                answer = words((await self.llm.chat(cfg, payload(cfg, question, 700, thinks="low"), 12.0))["choices"][0]["message"])
        except Exception as exc:
            print(f"[free] not known whether to send ({type(exc).__name__})", flush=True)
            return False
        return answer.strip().lstrip("“\"「").startswith("有")

    async def locate(self, image: bytes, what: str, x: float, y: float) -> list[tuple[float, float, float, float]]:
        """Where the local model sees it in a piece in full size around its first guess: boxes in 0..1000. Haiku needs no second look."""
        try:
            piece, (left, top, w, h) = await asyncio.to_thread(crop_around, image, round(x), round(y))
            ask = f"Locate every element with text “{what}”. Output their bbox coordinates in JSON: [{{\"bbox_2d\": [x1,y1,x2,y2]}}, ...]"
            told = await self.llm.short(self.cfg, [{"role": "user", "content": [_url(piece), {"type": "text", "text": ask}]}], 160)
            found = [(left + b[0] / 1000 * w, top + b[1] / 1000 * h, left + b[2] / 1000 * w, top + b[3] / 1000 * h) for b in parse_boxes(told)]
            print(f"[free look] {what[:40]!r} {x:.0f},{y:.0f} -> {[tuple(round(v) for v in b) for b in found]}", flush=True)
            return found
        except Exception as exc:
            print(f"[free] kept first guess ({type(exc).__name__})", flush=True)
            return []
