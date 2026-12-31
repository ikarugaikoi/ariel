"""talk.py <gone24|kept24|goneall|keptall> <seed>: gone/kept = thoughts of earlier requests thrown away or not (SRC decides), 24/all = how many requests are remembered
(24 was Ariel as it was: at the 25th the older half goes). One long talk from gen.py in one conversation on one desktop; every sentence is judged by itself.

Written for the version of 30 December, morning (commit f6f1d80): SRC=<its src folder>. For "kept" take `t.raw = ` out of the line `t.image = t.raw = t.small = None` in agent/free.py."""
import asyncio, contextlib, io, json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "bench/desktop")); arm, seed = sys.argv[1], int(sys.argv[2])
from world import *
from skydive_agent.agent import free as FR
from gen import gen
assert ("t.raw = t.small" in Path(FR.__file__).read_text()) == arm.startswith("gone")
if arm.endswith("all"): FR.FreeAgent.KEEP = 10 ** 6
SETUP, TALK = gen(seed); OUT = Path(__file__).resolve().parent / "runs" / f"g{seed:04}-{arm}.jsonl"; OUT.parent.mkdir(exist_ok=True); answers = []; _ask = FR.Brain.ask


async def counted(self, turns):
    t = time.monotonic(); got = await _ask(self, turns); u = self.usage[-1] if self.usage else {}
    answers.append(dict(prompt=u.get("prompt_tokens"), out=u.get("completion_tokens"), thought=len(got.raw or ""), s=round(time.monotonic() - t, 2), old=sum(1 for x in turns if x.role == "assistant"))); return got
FR.Brain.ask = counted


async def main():
    page = Page(); s = Session(page, SETUP); rows = []
    for n, (what, kind, chk, thread) in enumerate(TALK):
        log = io.StringIO(); answers.clear(); broke = None; r = {}; ok = False
        try:
            with contextlib.redirect_stdout(log):
                r = await s.tell(what); await asyncio.sleep(.25); f = s.rt.free; r["held"] = f.asked[0].kind if f.asked else None; ok = bool(chk(s.state(), " ".join(r["say"])))
        except Exception as exc: broke = f"{type(exc).__name__}: {str(exc)[:200]}"
        rows.append(dict(seed=seed, place=n, kind=kind, thread=thread, ok=ok, broke=broke, answers=list(answers), R=[r]))
        print("ok " if ok else "BAD", n, kind, thread, r.get("s"), what, "→", " ".join(r.get("say") or [])[:110].replace("\n", " "), broke or "", flush=True)
    await s.close(); page.close()
    OUT.with_suffix(".part").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)); OUT.with_suffix(".part").rename(OUT)
asyncio.run(main())
