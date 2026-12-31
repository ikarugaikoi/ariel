"""What each model is asked and how its answer is read. A made-up service, nothing leaves this Mac."""
import asyncio
import importlib.util
import io
import json
from pathlib import Path
from types import SimpleNamespace as NS

import httpx
import pytest
from PIL import Image

from skydive_agent.agent.brain import TOOLS, Brain, Turn
from skydive_agent.config import LLMConfig
from skydive_agent.llm import claude
from skydive_agent.llm.client import LLM, on_this_mac
from tests.fakes import picture

HERE, HOME = "http://127.0.0.1:8000/v1", "http://home:8001/v1"
SHOT = picture(200, (1920, 1080))


def served(answer, cfg=None):
    """(a brain, what the server was asked)"""
    asked = []

    async def server(req):
        if req.url.path.endswith("_dedup_health"):
            return httpx.Response(404)
        asked.append((req, json.loads(req.content)))
        out = answer(len(asked)) if callable(answer) else answer
        return out if isinstance(out, httpx.Response) else httpx.Response(200, json={"choices": [{"message": out if isinstance(out, dict) else {"content": out}}], "usage": {"prompt_tokens": 1234}})
    cfg = cfg or LLMConfig(dialect="qwen4", base_url=HERE, model="m", api_key_value="k")
    return Brain(LLM(cfg, http=httpx.AsyncClient(transport=httpx.MockTransport(server)))), asked


TALK = [Turn("user", "用户说：点登录", SHOT, (1920, 1080)), Turn("assistant", "", calls=[{"id": "a", "name": "click", "args": {"x": 1, "y": 2, "what": "登录"}}], raw="想了想"),
        Turn("tool", results=[("a", "做了。")], image=SHOT, size=(1920, 1080))]


def test_the_local_model_gets_the_whole_talk_and_its_tools():
    b, asked = served({"content": "", "reasoning_content": "再想想", "tool_calls": [{"id": "b", "function": {"name": "key", "arguments": '{"keys": "enter"}'}}, {"function": {"name": "wait", "arguments": "{broken"}}]})
    reply = asyncio.run(b.ask(TALK))
    req, body = asked[0]
    assert [m["role"] for m in body["messages"]] == ["system", "user", "assistant", "tool", "user"] and body["messages"][2]["reasoning_content"] == "想了想"
    assert body["temperature"] == 0 and body["chat_template_kwargs"]["enable_thinking"] and [t["function"]["name"] for t in body["tools"]] == [t["name"] for t in TOOLS] and req.headers["authorization"] == "Bearer k"
    assert reply.calls[0] == {"id": "b", "name": "key", "args": {"keys": "enter"}} and reply.calls[1]["args"] == {} and reply.raw == "再想想" and b.size == 1234


def test_the_next_answer_can_be_asked_for_without_thinking():
    b, asked = served("好")
    b.brief = True
    asyncio.run(b.ask(TALK))
    assert asked[0][1]["chat_template_kwargs"] == {"enable_thinking": False}


def test_another_servers_own_words_are_not_used():
    b, asked = served("<think>嗯</think>好的", LLMConfig(dialect="openai", base_url="https://api.example.com/v1", model="m", api_key_value="k"))
    assert asyncio.run(b.ask(TALK)).text == "好的"
    assert not {"chat_template_kwargs", "reasoning_effort", "temperature"} & set(asked[0][1])


def test_is_it_there_yet():
    b, asked = served(lambda n: "是" if n == 2 else "否。")
    assert [asyncio.run(b.glance(SHOT, "变亮")) for _ in range(2)] == [False, True]
    assert asked[0][1]["max_tokens"] == 3


def test_a_second_look_gives_places_on_the_whole_picture():
    b, _ = served('[{"bbox_2d": [500, 500, 520, 540]}, {"bbox_2d": [900, 1, 2, 3]}]')
    (x1, y1, x2, y2), = asyncio.run(b.locate(SHOT, "登录", 500, 500))
    assert abs(x1 - 500) < 1 and abs(y1 - 500) < 1 and 9 < x2 - x1 < 11 and 19 < y2 - y1 < 21  # a piece of a half each way
    broken, _ = served(httpx.Response(500))
    assert asyncio.run(broken.locate(SHOT, "登录", 500, 500)) == []


# ---------------------------------------------------------------- Claude

class Claude:
    def __init__(self, *answers):
        self.answers, self.asked, self.messages = list(answers), [], self

    def with_options(self, **k):
        return self

    async def create(self, **k):
        self.asked.append(k)
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a


def said(*blocks, stop="end_turn"):
    return NS(content=list(blocks), stop_reason=stop, usage=NS(input_tokens=10, cache_read_input_tokens=300, cache_creation_input_tokens=None))


def haiku(monkeypatch, *answers):
    service = Claude(*answers)
    monkeypatch.setattr(claude, "_api", service)
    return Brain(LLM(LLMConfig(dialect="claude", base_url="https://api.anthropic.com", model="claude-haiku-5-5"))), service


def test_claude_gets_the_talk_in_its_own_format(monkeypatch):
    raw = [NS(type="thinking", thinking=""), NS(type="tool_use", id="t", name="click", input={"x": 960, "y": 540, "what": "登录"})]
    b, service = haiku(monkeypatch, said(*raw, stop="tool_use"), said(NS(type="text", text="好了。")))
    reply = asyncio.run(b.ask(TALK[:1]))
    assert reply.calls == [{"id": "t", "name": "click", "args": {"x": 960, "y": 540, "what": "登录"}}] and reply.raw == raw and b.size == 310
    assert b.to_thousand(960, 540, (1920, 1080)) == (500, 500) and not b.at_home
    assert asyncio.run(b.ask([TALK[0], reply, TALK[2]])).text == "好了。"
    first, second = service.asked
    assert "像素" in first["system"][0]["text"] and first["thinking"] == {"type": "adaptive"} and "temperature" not in first and [t["name"] for t in first["tools"]] == [t["name"] for t in TOOLS]
    assert second["messages"][1]["content"] == raw and second["messages"][2]["content"][0]["type"] == "tool_result"  # its own thoughts go back unchanged
    assert "cache_control" in second["messages"][-1]["content"][-1] and "cache_control" not in json.dumps(second["messages"][0], default=str)


def test_claude_is_asked_whether_to_send_without_an_empty_system(monkeypatch):
    b, service = haiku(monkeypatch, said(NS(type="text", text="有")))
    assert asyncio.run(b.told_to_send("把这条发给他")) is True
    assert "system" not in service.asked[0] and service.asked[0]["messages"][0]["content"][0]["text"].endswith("把这条发给他")


def test_what_goes_wrong_with_claude_is_said(monkeypatch):
    anthropic = pytest.importorskip("anthropic")
    import httpx2
    refused = lambda status, text, kind: kind(text, response=httpx2.Response(status, request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages"), json={}), body=None)  # noqa: E731
    for exc, word in ((refused(400, "Your credit balance is too low to access the Anthropic API", anthropic.BadRequestError), "额度"), (refused(429, "slow down", anthropic.RateLimitError), "太快"), (refused(401, "no", anthropic.AuthenticationError), "密钥"),
                      (anthropic.AnthropicError("no credentials"), "密钥"), (TypeError("Could not resolve authentication method"), "密钥")):
        b, _ = haiku(monkeypatch, exc)
        with pytest.raises(Exception) as got:
            asyncio.run(b.ask(TALK[:1]))
        assert word in b.trouble(got.value), exc
    b, _ = haiku(monkeypatch, said(stop="refusal"))
    assert "不肯" in asyncio.run(b.ask(TALK[:1])).text


# ---------------------------------------------------------------- the server at home, seen from the laptop

def at_home(asked):
    """The real program that stands before the server at home, and a made-up server behind it. (its app, what came over the net)"""
    spec = importlib.util.spec_from_file_location("image_dedup_proxy", Path(__file__).parents[1] / "scripts/image_dedup_proxy.py")
    proxy = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(proxy)

    async def server(req):
        asked.append(json.loads(req.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": "好"}}], "usage": {}})
    return lambda: proxy.create_app("http://127.0.0.1:8000", httpx.AsyncClient(transport=httpx.MockTransport(server)))


def test_a_picture_goes_home_only_once_and_the_model_notices_nothing():
    asked, sent = [], []
    fresh = at_home(asked)
    way = {"app": httpx.ASGITransport(app=fresh())}

    class Net(httpx.AsyncBaseTransport):
        async def handle_async_request(self, req):
            sent.append(len(req.content))
            return await way["app"].handle_async_request(req)
    cfg = LLMConfig(dialect="qwen4", base_url=HOME, model="m", own_server=HOME, api_key_value="k")
    b = Brain(LLM(cfg, http=httpx.AsyncClient(transport=Net())))
    assert b.at_home and not on_this_mac(cfg)
    plain, seen = served("好")
    asyncio.run(plain.ask(TALK))

    async def three():
        await b.ask(TALK)
        await b.ask(TALK)
        way["app"] = httpx.ASGITransport(app=fresh())  # started anew, it knows none of them
        await b.ask(TALK)
    asyncio.run(three())
    assert asked == [seen[0][1]] * 3  # the very question as if the server stood on this Mac
    health, first, second, told, again = sent
    assert second < first - len(SHOT) and told == second and again == first


def test_only_questions_go_through_to_the_server_at_home():
    asked = []

    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=at_home(asked)()), base_url="http://home") as c:
            assert [(await c.get(p)).status_code for p in ("/admin", "/v1/models", "/")] == [404] * 3
            for junk in (b"", b"[]", b'{"messages": 5}', b'{"messages": [{"content": [{"type": "image_url"}]}]}'):
                assert (await c.post("/v1/chat/completions", content=junk)).status_code == 400
            assert (await c.post("/v1/chat/completions", json={"messages": [{"content": [{"type": "image_url", "image_url": {"url": "cache://x"}}]}]})).json()["missing_keys"] == ["x"]
    asyncio.run(run())
    assert not asked


def test_what_nobody_waits_for_any_more_is_not_thought_about_at_home():
    """Half a sentence was thought about, then came the rest."""
    ended = []

    async def server(req):
        try:
            await asyncio.sleep(5)
        except asyncio.CancelledError:
            ended.append("given up")
            raise

    async def run():
        spec = importlib.util.spec_from_file_location("image_dedup_proxy", Path(__file__).parents[1] / "scripts/image_dedup_proxy.py")
        proxy = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(proxy)
        app = proxy.create_app("http://127.0.0.1:8000", httpx.AsyncClient(transport=httpx.MockTransport(server)))
        inbox, sent = [{"type": "http.request", "body": b'{"messages": []}', "more_body": False}], []

        async def receive():
            if inbox:
                return inbox.pop()
            await asyncio.sleep(.05)
            return {"type": "http.disconnect"}

        async def send(m):
            sent.append(m)
        await asyncio.wait_for(app({"type": "http", "method": "POST", "path": "/v1/chat/completions", "raw_path": b"/v1/chat/completions", "query_string": b"", "headers": [], "scheme": "http", "server": ("home", 1), "client": ("me", 2), "root_path": "", "http_version": "1.1"}, receive, send), 2)
        await asyncio.sleep(.01)
    asyncio.run(run())
    assert ended == ["given up"]


def test_a_server_without_it_gets_them_as_before():
    b, asked = served("好", LLMConfig(dialect="qwen4", base_url=HOME, model="m", own_server=HOME))
    asyncio.run(b.ask(TALK))
    assert "cache_key" not in json.dumps(asked[0][1])


@pytest.mark.parametrize("url,own,exc,words", [
    (HERE, "", httpx.ConnectError("x"), "本地模型没有回应。"), (HOME, HOME, httpx.ConnectError("x"), "连不上家里的千问。"), (HOME, HOME, httpx.ReadTimeout("x"), "本地模型没有回应。"), ("https://api.example.com/v1", "", httpx.ConnectError("x"), "连不上 api.example.com。")])
def test_who_did_not_answer_is_said(url, own, exc, words):
    assert Brain(LLM(LLMConfig(base_url=url, own_server=own))).trouble(exc) == words


def test_a_slip_of_the_ear_stays_when_the_model_is_away():
    b, _ = served(httpx.Response(500))
    assert asyncio.run(b.llm.proofread("去京东玩", "", [])) == "去京东玩"
    b, _ = served("去京都玩")
    assert asyncio.run(b.llm.proofread("去京东玩", "", [])) == "去京都玩"
    assert Image.open(io.BytesIO(SHOT)).size == (1920, 1080)


def test_a_quick_look_of_haikus_is_without_thinking(monkeypatch):
    """Nothing was said about it, and so it thought before each look, on a screen where moments count."""
    asked = []

    async def ask(**question):
        asked.append(question)
        return NS(content=[NS(type="text", text="是")])
    monkeypatch.setattr(claude, "ask", ask)
    b = Brain(NS(cfg=LLMConfig(dialect="claude", base_url="https://api.anthropic.com", model="claude-haiku-5-5")))
    assert asyncio.run(b.glance(SHOT, "变亮", SHOT)) and asyncio.run(b.glance(SHOT, "变亮", SHOT, closely=True))
    assert asked[0]["thinking"] == {"type": "disabled"} and asked[1]["thinking"] == {"type": "adaptive"} and asked[1]["output_config"] == {"effort": "low"}
    assert [p["type"] for p in asked[0]["messages"][0]["content"]] == ["text", "image", "text", "image", "text"]
