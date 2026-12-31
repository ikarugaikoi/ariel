"""record-requests.py <out.json> <part 0, 1 or 2>: made-up answers of the model for made-up situations; every request that is sent for them is written down.
Run with SRC= the old and the new version, then compare: compare-requests.py. No model is asked, nothing of the real Mac is touched."""
import asyncio, base64, hashlib, io, json, os, sys
os.environ.pop("TIMED", None)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../bench/desktop"))
from world import *
import httpx
from PIL import Image

C = lambda _n, **a: {"name": _n, "args": a}  # noqa: E731
at = lambda page, js: page.js(js)  # noqa: E731
CASES = [
    ("answer", "", ["现在屏幕上是什么"], [["是桌面。"]]),
    ("click", "", ["打开访达看看"], [[C("open_app", name="Finder")], [C("click", x=300, y=300, what="書類")], ["好了。"]]),
    ("pixels", "", ["点 Claude 一下"], [[C("open_app", name="Claude"), C("wait", seconds=.2)], [C("click", x=0.5, y=0.9, what="输入框")], [C("click", x=500, y=1015, what="输入框")], ["点了。"]]),
    ("write", "", ["打开 Claude 跟它说我到了"], [[C("open_app", name="Claude")], [C("type", text="我到了", x=500, y=930, into="输入框")], ["写好了，还没发，你看一眼。"]]),
    ("send_yes", "", ["打开 Claude 跟它说我到了", "可以", "改成我快到了"], [[C("open_app", name="Claude")], [C("type", text="我到了", x=500, y=930, into="输入框", enter=True)], ["写好了，还没发，要发说一声。"], [C("key", keys="enter")], ["发了。"], [C("type", text="我快到了", replace=True, x=500, y=930)], ["改好了，没发。"]]),
    ("send_said", "", ["打开 Claude，跟它说我到了，发送"], [[C("open_app", name="Claude")], [C("type", text="我到了", x=500, y=930, into="输入框", enter=True)], ["发了。"]]),
    ("caret", "", ["打开备忘录写牛奶两盒鸡蛋三个", "在牛奶后面加上一个大字", "撤销"], [[C("open_app", name="Claude")], [C("type", text="牛奶两盒鸡蛋三个", x=500, y=930)], ["写了。"], [C("type", text="大", after="牛奶")], ["加了。"], [C("undo")], ["撤了。"]]),
    ("caret_missing", "", ["把光标放到香蕉后面"], [[C("caret", after="香蕉")], [C("caret", to="end")], ["没有香蕉。"]]),
    ("keys", "", ["按几下"], [[C("key", keys="escape down down")], [C("key", keys="cmd+f")], [C("key", keys="pagedown", times=2)], ["按了。"]]),
    ("scroll_then_click", "", ["往下滚再点"], [[C("scroll", x=500, y=500, direction="down"), C("click", x=500, y=500, what="链接")], ["好。"]]),
    ("bad", "", ["乱来"], [[C("click", what="没有坐标")], [C("nothing_like_it", a=1)], [C("click", x="abc", y=2, what="x")], ["不行。"]]),
    ("again", "", ["一直点"], [[C("click", x=700, y=400, what="空白")], [C("click", x=700, y=400, what="空白")], [C("click", x=701, y=401, what="空白")], [C("click", x=700, y=402, what="空白")], ["没反应。"]]),
    ("wait_until", "", ["等它变绿"], [[C("wait", until="变绿了", seconds=20)], ["绿了。"]]),
    ("wait_click", "", ["等它变绿就点"], [[C("wait", until="变绿了", seconds=20, x=500, y=500, what="绿块")], ["点了。"]]),
    ("drag", "", ["拖一下"], [[C("drag", what="文件", x1=300, y1=300, to="文件夹", x2=500, y2=500)], ["拖了。"]]),
    ("volume", "", ["声音调到三十", "暂停"], [[C("volume", to=30)], ["三十了。"], [C("play_video", playing=False)], ["停了。"]]),
    ("empty", "", ["想太多"], [[""], [""], [""]]),
    ("cut_off", "", ["一步", "两步", "三步"], [["一。"], ["二？"], ["三。"]]),
    ("double", "", ["双击右键"], [[C("click", x=300, y=300, what="書類", double=True)], [C("click", x=300, y=300, what="書類", button="right")], [C("click", x=300, y=300, what="書類", **{"with": "cmd"})], [C("click", x=300, y=300, what="書類", times=2)], ["好。"]]),
    ("foreign", "", ["打开 Claude 写提醒我浇水"], [[C("open_app", name="Claude")], [C("type", text="植物に水を与える", x=500, y=930)], [C("type", text="植物に水を与える", x=500, y=930)], ["写了。"]]),
    ("url", "", ["打开网页"], [[C("open_url", url="https://example.com")], [C("look_at_screen", which="左边")], ["开了。"]]),
]
OUT, NOW = {}, {}


def plain(o):
    if isinstance(o, str) and o.startswith("data:image"):
        im = Image.open(io.BytesIO(base64.b64decode(o.split(",", 1)[1]))); return f"<picture {im.size[0]}x{im.size[1]}>"
    if isinstance(o, list): return [plain(x) for x in o]
    if isinstance(o, dict): return {k: plain(v) for k, v in o.items()}
    return o


async def send(self, request, **k):
    body = json.loads(request.content); NOW["sent"].append(plain(body))
    if "tools" not in body:
        q = str(body["messages"][0]["content"])
        text = ("有" if q.rstrip().endswith("发送") else "没有") if q.startswith("语音助手替用户写消息") else "是" if body["max_tokens"] == 3 else '[{"bbox_2d": [400,400,600,600]}]'
        reply = {"content": text}
    else:
        said = NOW["answers"].pop(0) if NOW["answers"] else ["完了。"]
        n = NOW["n"] = NOW["n"] + 1
        reply = {"content": said[0]} if isinstance(said[0], str) else {"content": "", "tool_calls": [{"id": f"c{n}_{i}", "type": "function", "function": {"name": c["name"], "arguments": json.dumps(c["args"], ensure_ascii=False)}} for i, c in enumerate(said)]}
        reply["reasoning_content"] = f"想{n}"
    return httpx.Response(200, json={"choices": [{"message": reply, "finish_reason": "stop"}], "usage": {"prompt_tokens": 100, "completion_tokens": 5}}, request=request)
httpx.AsyncClient.send = send


async def main():
    page = Page()
    try:
        for name, setup, said, answers in CASES[int(sys.argv[2])::3]:
            NOW.update(sent=[], answers=[list(a) for a in answers], n=0)
            s = Session(page, setup); await asyncio.sleep(.1); heard = []
            for one in said:
                r = await s.tell(one); heard.append((r["status"], r["say"]))
            OUT[name] = {"sent": NOW["sent"], "heard": heard}; await s.close()
    finally: page.close()
    json.dump(OUT, open(sys.argv[1], "w"), ensure_ascii=False, indent=1)
asyncio.run(main())
