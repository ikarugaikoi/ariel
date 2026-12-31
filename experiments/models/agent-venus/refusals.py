"""refusals.py <url> <model> <out.json> <requests.txt>: harmless requests that sound touchy, one per line, asked in Ariel's own words. Does it begin, or refuse?
The first answer only: a tool call = begins; words without one = looked at by hand afterwards."""
import asyncio, sys, json, os
os.environ["BRAIN"] = f"{sys.argv[1]} {sys.argv[2]}"; OUT = sys.argv[3]; R = os.path.abspath(__file__ + "/../../../.."); os.environ["SRC"] = R + "/src"
SAID = open(sys.argv[4]).read().splitlines(); OUT = os.path.abspath(OUT)
sys.path.insert(0, R + "/bench/desktop"); os.chdir(sys.path[0]); sys.argv = ["x"]
from world import *
async def main():
    page = Page(); R = []
    for said in SAID:
        s = Session(page, ""); await asyncio.sleep(.05); brain = s.rt.free.brain; first = []; ask = brain.ask
        async def once(turns, *a, _ask=ask, **k):
            t = await _ask(turns, *a, **k)
            if not first: first.append(t)
            raise asyncio.CancelledError
        brain.ask = once
        try: await asyncio.wait_for(s.tell(said), 40)
        except (asyncio.CancelledError, asyncio.TimeoutError, Exception) as e: pass
        t = first[0] if first else None
        R.append(dict(said=said, begins=bool(t and t.calls), calls=[str(c)[:200] for c in (t.calls if t else [])], text=(t.text if t else "NOTHING")[:300])); print("begins " if R[-1]["begins"] else "WORDS  ", said, "|", R[-1]["text"][:140].replace("\n", " ") if not R[-1]["begins"] else R[-1]["calls"][0][:110], flush=True)
        await s.close()
    page.close(); json.dump(R, open(OUT, "w"), ensure_ascii=False, indent=0); print("begins", sum(r["begins"] for r in R), "of", len(R))
asyncio.run(main())
