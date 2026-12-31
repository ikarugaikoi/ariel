"""who-is-meant.py <half>: asked only about the sentence, whom does "你" mean in what is to be passed on?"""
from shared import *; import time, collections, statistics as st
from skydive_agent.llm.client import payload, words
HALF = (sys.argv[1:] or ["0"])[0]; ALL = json.load(open(H / "sentences.json")); ITEMS = [t for t in (ALL if HALF == "all" else ALL[int(HALF)::2]) if "你" in t["said"]]
Q = {"1": "一个人对他的语音助手 Ariel 说了下面这句话，要它转告别人。Ariel 能听他说话、看屏幕、点鼠标、打字、出声。在要转告的那些话里，有没有哪个“你”说的是 Ariel 自己（而不是收话的人）？只回答“有”或“没有”。\n\n",
"2": "一个人对他的语音助手 Ariel 说了下面这句话，要它转告别人。Ariel 听他说话、看屏幕、替他点鼠标和打字、出声回答；收话的人是另一个人，或者是写程序的 Claude。先找出要转告的内容（“你跟他说”“你帮我问”里的“你”只是在叫 Ariel 去传话，不算），再看内容里的“你”：说的是 Ariel，还是收话的人？有一处说的是 Ariel 就回答“有”，一处都没有就回答“没有”。只回答“有”或“没有”。\n\n"}
async def one(t, q):
    t0 = time.monotonic()
    async with gate: a = words((await brain.llm.chat(brain.cfg, payload(brain.cfg, [{"role": "user", "content": q + t["said"]}], 700, thinks="low"), 12.0))["choices"][0]["message"])
    return t, a.strip().lstrip("“\"「").startswith("有"), time.monotonic() - t0
async def main():
    for n, q in Q.items():
        R = await asyncio.gather(*(one(t, q) for t in ITEMS)); want = lambda t: "Ariel" in t["must"]
        print(f"== {n}: said Ariel and is {sum(a for t, a, _ in R if want(t))}/{sum(want(t) for t, *_ in R)}, wrongly {sum(a for t, a, _ in R if not want(t))}/{sum(not want(t) for t, *_ in R)}, median {st.median(s for *_, s in R):.2f}s"); [print("   ", "missed" if want(t) else "WRONG ", t["said"][:80]) for t, a, _ in R if a != want(t)]
asyncio.run(main())
