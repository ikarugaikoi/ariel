"""exam.py [half 0/1/all] [WAY=first|used|looks-up] [M=haiku]: which of the user's commands it runs for a sentence, and that it runs none when they are only spoken of.
The table is made up, and nothing is run here."""
import asyncio, copy, os, sys, time
from pathlib import Path
H = Path(__file__).resolve().parent; ROOT = H.parents[2]; sys.dont_write_bytecode = True; sys.path[:0] = [str(ROOT / "src"), str(ROOT / "bench/desktop")]
import give_way; give_way.on()
from skydive_agent.actions import commands as C
from skydive_agent.agent import brain as BR
from skydive_agent.config import load_config
from skydive_agent.llm.client import LLM
cfg = load_config(str(ROOT / "config.toml")); cfg.llm.dialect, cfg.llm.base_url, cfg.llm.model = "qwen4", "http://127.0.0.1:8000/v1", "Qwen4-35B-A3B-GSQ-RCO-IQ3_S"
if os.environ.get("M") == "haiku": cfg.llm.dialect, cfg.llm.base_url, cfg.llm.model = "claude", "https://api.anthropic.com", "claude-haiku-5-5"  # costs money
brain = BR.Brain(LLM(cfg.llm)); gate = asyncio.Semaphore(3)
WAYS = {"first": "执行用户自己存好的一条命令。他要的事就是其中一条做的事时，用这个，不管他用什么说法；别去屏幕上点，也别在终端里打。他只是提到、问起这件事，或者那是要写给别人的话，就不要用",
        "used": "执行用户自己存好的一条命令。只在他叫你现在就做这件事的时候用，不管他用什么说法；别去屏幕上点，也别在终端里打。他只是问起（要多久、怎么弄、好了没有、为什么）、提到，或者那是要写给别人的话，都不要用",
        "looks-up": "执行用户自己存好的一条命令。只在他叫你现在就做这件事，或者他想知道的正是它能查出来的（“硬盘快满了吗”）时用，不管他用什么说法；别去屏幕上点，也别在终端里打。他只是问起（要多久、怎么弄、好了没有、为什么）、提到，或者那是要写给别人的话，都不要用"}
WAY = os.environ.get("WAY", "used"); known_tools = BR.tools
def tools(): t = copy.deepcopy(known_tools()); t[-1]["description"] = WAYS[WAY]; return t
BR.tools = tools
W, OFF, BAK, LAMP, DISK = "把我的 Windows 电脑开机", "把我的 Windows 电脑关机", "把照片备份到移动硬盘", "开台灯", "看这台 Mac 的硬盘还剩多少"
C.known = lambda: [C.Command(x, "true") for x in (W, OFF, BAK, LAMP, DISK)]
YES = [(W, s) for s in ("Windows 开机", "打开 Windows 电脑", "呃，帮我把那台 Windows 开起来", "把 Windows 叫醒", "我要用一下 Windows，先开着", "启动 Windows 那台机器", "Windows 开一下吧", "帮我开一下 PC，就那台 Windows 的", "唤醒我的 Windows 电脑",
        "等会儿要打游戏，把 Windows 先开了", "温斗士开机", "Windowsを起動して", "turn on my Windows PC", "开 Windows", "嗯，那个，Windows 电脑，开机")] + \
      [(OFF, s) for s in ("Windows 关机", "不用 Windows 了，关了吧", "把 Windows 那台关掉", "Windows 可以睡了，给它关机")] + \
      [(BAK, s) for s in ("照片备份一下", "把照片都存到移动硬盘上", "备份照片", "该备份照片了，弄一下吧")] + \
      [(LAMP, s) for s in ("开灯", "把台灯打开", "有点暗，台灯开一下", "灯打开")] + \
      [(DISK, s) for s in ("硬盘还剩多少", "我这台 Mac 还有多少空间", "看一下磁盘空间够不够", "这个电脑硬盘快满了吗")]
NO = [(None, s) for s in ("Windows 怎么开机这么慢啊", "跟 Claude 说 Windows 开机了", "问一下 Claude，Windows 开机的命令是什么", "我昨天 Windows 电脑开了一晚上", "搜一下 Windows 怎么设置自动开机", "打开 Safari 浏览器", "把窗口关掉", "Windows 和 Mac 哪个好用",
        "告诉小王我的 Windows 电脑开机了", "在备忘录里写，明天把 Windows 开机", "先别开 Windows", "你会不会开 Windows 电脑", "备份照片要多久啊", "让 Claude 写一个备份照片的脚本", "打开照片", "把刚才那句删掉", "台灯多少钱，帮我搜一下", "提醒我晚上关台灯",
        "跟妈妈说我把灯打开了", "硬盘坏了怎么办，搜一下", "把屏幕亮度调高", "新建一个窗口", "关掉这个标签页", "打开终端", "Mac 要不要重启一下啊", "刚刚 Windows 开机成功了吗", "往下滚一点", "给小王发一句，移动硬盘在我这儿，发送", "Windows 更新是什么意思", "我说的是窗口，不是 Windows")]
HALF = (sys.argv[1:] or ["all"])[0]; ITEMS = YES + NO if HALF == "all" else (YES + NO)[int(HALF)::2]


async def one(want, said):
    picture = (H.parent / "you-means-ariel/pictures/chat-Claude.jpg").read_bytes()  # drawn by draw-chats.py there
    async with gate: a = await brain.ask([BR.Turn("user", f"最前面：Claude，窗口“Claude”；光标在一个输入框里，框是空的。；开着的应用：Finder、LINE、Safari、Claude\n用户说：{said}" + (BR.PASS_ON if "你" in said else ""), picture, (1920, 1080))])
    got = [c["args"].get("which") for c in a.calls if c["name"] == "run_command"]
    return (got == [want] if want else not got), want, said, got, [c["name"] for c in a.calls], a.text[:60]
async def main():
    R = await asyncio.gather(*(one(w, s) for w, s in ITEMS)); y = [r for r in R if r[1]]; n = [r for r in R if not r[1]]
    print(f"{cfg.llm.model} {WAY}: to be run {sum(r[0] for r in y)}/{len(y)}, not to be run {sum(r[0] for r in n)}/{len(n)}")
    for r in R:
        if not r[0]: print("  ", r[1:])
asyncio.run(main())
