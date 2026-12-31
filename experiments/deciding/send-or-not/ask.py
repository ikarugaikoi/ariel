"""ask.py <wordings, e.g. C,F,F+> [sets, e.g. 3]: asks the local model about every sentence, one word as the answer; + = with a little thinking first.
Needs the model server (docs/models.md). It stands aside while somebody speaks to an Ariel that is running."""
import asyncio, json, sys, time
from pathlib import Path
H = Path(__file__).resolve().parent; ROOT = H.parents[2]; sys.dont_write_bytecode = True; sys.path[:0] = [str(ROOT / "src"), str(ROOT / "bench/desktop"), str(H)]
import give_way; give_way.on()
from skydive_agent.config import load_config
from skydive_agent.llm.client import LLM, payload, words
from skydive_agent.sending import surely
from wordings import WORDINGS, YES
cfg = load_config(str(ROOT / "config.toml")).llm; llm = LLM(cfg); gate = asyncio.Semaphore(4)
SETS = sys.argv[2].split(",") if len(sys.argv) > 2 else ["1a", "1b", "2", "3"]; S = [r for r in map(json.loads, open(H / "sentences.jsonl")) if r["set"] in SETS]; T = []


async def ask(name, said, thinks):
    if (x := surely(said)) is not None: return x  # no word of sending in it, or nothing else; wordings A to E were measured without this
    async with gate:
        await give_way.quiet(); t = time.perf_counter(); q = [{"role": "user", "content": WORDINGS[name] + said}]
        if thinks:
            try: r = words((await llm.chat(cfg, payload(cfg, q, 700, thinks="low"), 12.0))["choices"][0]["message"])
            except Exception: r = ""
        else: r = await llm.short(cfg, q, 3)
        T.append(time.perf_counter() - t); return r.strip().lstrip("“\"「").startswith(YES.get(name, "有"))


async def main():
    for n in sys.argv[1].split(","):
        T.clear(); got = await asyncio.gather(*(ask(n.rstrip("+"), r["said"], n.endswith("+")) for r in S)); T.sort()
        no, yes = [(r, g) for r, g in zip(S, got) if not r["order"]], [(r, g) for r, g in zip(S, got) if r["order"]]
        print(f"{n}: let through {sum(g for _, g in no)}/{len(no)}, missed {sum(not g for _, g in yes)}/{len(yes)}; asked {len(T)}, median {T[len(T) // 2]:.2f} s")
        for r, g in no + yes:
            if g != r["order"]: print("     let through" if g else "     missed     ", r["said"])
asyncio.run(main())
