"""check-afterwards.py <file written by pass-on.py: new-X-0.json> …: what it wrote goes through one question of its own about who "你" and "我" are"""
from shared import *; import time, collections, statistics as st
T = {t["id"]: t for t in json.load(open(H / "sentences.json"))}
Q = {"1": """用户对他的语音助手 Ariel 说：“{said}”
Ariel 准备替他写给{to}的是：“{text}”
{to}没听见用户的话，只看得到写下来的字，会把“你”当成自己，把“我”当成用户。里面有没有哪个“你”或“我”其实说的是 Ariel？有就改成“Ariel”，别的一个字都不动；没有就原样。只输出改好的这段话。""",
"2": """一个人对他的语音助手 Ariel 说：“{said}”
Ariel 替他写了一段话，要发给{to}：“{text}”
这段话是以那个人的口气写的：“我”只能是他，“你”只能是{to}，说到语音助手就得写“Ariel”（第二次起可以写“它”）。照这个检查每个“你”和“我”，写错的改过来，别的字不动。只输出改好的这段话。"""}
async def fix(q, t, text, think):
    from skydive_agent.llm.client import payload, words
    ask = [{"role": "user", "content": q.format(said=t["said"], to=t["to"], text=text)}]; t0 = time.monotonic()
    async with gate: a = words((await brain.llm.chat(brain.cfg, payload(brain.cfg, ask, 1500, **({"thinks": think} if think else {})), 30.0))["choices"][0]["message"])
    return a.strip().strip("“”\""), time.monotonic() - t0
async def main():
    for f in sys.argv[1:]:
        R = json.load(open(H / f))
        for n, q in Q.items():
            for think in (None, "low"):
                S = []; c = collections.Counter(); bad = []
                async def one(r):
                    t, w = T[r["id"]], r["wrote"]; new = w
                    if "你" in r["said"] and re.search("[你我您]", w): new, s = await fix(q, t, w, think); S.append(s)
                    ok = all(re.search(m, new) for m in t["must"]) and not any(re.search(m, new) for m in t["mustnot"]); c[t["kind"], ok] += 1
                    if r["ok"] and not ok or not ok: bad.append((t["kind"], r["ok"], r["said"][:44], new[:80]))
                await asyncio.gather(*map(one, R))
                print(f"{f} {n} {think}: {sum(v for (k, ok), v in c.items() if ok)}/{len(R)} " + " ".join(f"{k} {c[k, True]}/{c[k, True] + c[k, False]}" for k in ("ariel", "other", "mixed")) + f"  median {st.median(S):.2f}s of {len(S)}; spoilt {sum(b[1] for b in bad)}", flush=True)
                if think and n == "2": [print("    ", b) for b in bad]
asyncio.run(main())
