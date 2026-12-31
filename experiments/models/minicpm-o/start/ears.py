"""ears.py <cases.json> <wav folder> <out.jsonl> [shard k/n]   every clip in its own session; writes the requests the model noted and when"""
import asyncio, sys
from client import *
cases, wavs, out = json.load(open(sys.argv[1])), pathlib.Path(sys.argv[2]), sys.argv[3]; k, n = map(int, (sys.argv[4] if len(sys.argv) > 4 else "0/1").split("/")); APPS = json.load(open(os.environ.get("APPS") or pathlib.Path(__file__).parent.parent / "squeezed/apps.example.json"))
P = ("你是这台 Mac 的语音指令记录员。你一直在听用户说话，只记录用户叫电脑做的事。\n命令可以很短，只有一两个词也是完整的命令，比如“全屏”“暂停”“往下滚”。用户说完一条完整的命令，就马上调用一次 do。"
     "request 照抄用户的原话，一个字都不要改，不要换成别的说法，也不要补充用户没说的内容。\n用户还没说完、停下来想的时候，等他说完，再一次记下整件事。用户自言自语、跟别人说话、随口感叹、只是在说一件事，都不是叫电脑做事：什么都不要做。不要说话。\n"
     "用户要打开或切换应用时，应用名照下面的写法：" + "、".join(APPS) + "。")
T = [fn("do", "记下用户叫电脑做的一件事，交给本机的助手去做", request={"type": "string", "description": "用户的原话"})]
async def main():
    f = open(out, "a")
    for j, c in enumerate(cases):
        if j % n != k: continue
        x = np.concatenate([quiet(0.6), clip(wavs / c["file"]), quiet(3.4)]); loud = np.nonzero(np.abs(x) > 0.02)[0]; end = (loud[-1] + 1) / SR if len(loud) else len(x) / SR - 3.4
        r = await session(x, P, T, stop=lambda o, u: bool(o["calls"]) and u > o["calls"][0]["second"])
        print(json.dumps(dict(file=c["file"], requests=[dict(text=str((q.get("arguments") or {}).get("request", "")), after_s=round(q["second"] + 1 + q["after"] - end, 2)) for q in r["calls"]], ms=r["ms"]), ensure_ascii=False), file=f, flush=True)
asyncio.run(main())
