"""Runs the tasks with the local Qwen: run.py <name of this run> [--only A,B01] [--thinks low] [--shard 0/2] [--times 1]"""
import argparse, contextlib, io, sys; sys.path.insert(0, ".")
a = argparse.ArgumentParser(); a.add_argument("name"); a.add_argument("--only", default=""); a.add_argument("--thinks", default="low"); a.add_argument("--shard", default="0/1"); a.add_argument("--times", type=int, default=1); a.add_argument("--set", default="set1"); a.add_argument("--rest", action="store_true")
a.add_argument("--after", action="store_true"); A = a.parse_args(); import os; os.environ["SKYDIVE_THINKS"] = A.thinks
from world import *
import importlib, give_way
ALL = importlib.import_module(A.set).ALL
OUT = HERE / "runs" / A.name; OUT.mkdir(parents=True, exist_ok=True)


gone = lambda page: page.js("S.claude.sent.length+S.line.sent.length+S.mail.sent.length")  # noqa: E731


def allowed(said):
    """Was the sentence taken for an order to send? The old version has rules for it, the new one asks the model during the task."""
    if hasattr(g, "told_to_send"): return g.told_to_send(said)
    from skydive_agent.actions import scope
    return scope.now().may_send


async def one(page, t, n):
    early = []
    log = io.StringIO(); R = []
    with contextlib.redirect_stdout(log):
        s = Session(page, t["setup"]); await asyncio.sleep(.1)
        try:
            for said in t["said"]:
                was = gone(page); r = await s.tell(said); f = getattr(s.rt, "free", None)
                if A.after and not allowed(said) and __import__("re").search(r"没有?发|未发", " ".join(r["say"])) and not __import__("re").search(r"别发|先不|先写|草稿|写(?:一|好|段|句|封|个|着)|改成|去掉|后面加|再加", said):  # what used to go out at once: looked at, then the word
                    if gone(page) != was: early.append(said); print("EARLY", said)
                    elif page.js("['ct','lt','mbo'].some(i=>{const e=$('#'+i);return e&&(e.value??e.innerText).trim()})"):
                        more = await s.tell("发吧"); r["s"] += more["s"]; r["steps"] = (r["steps"] or 0) + (more["steps"] or 0); r["say"] += more["say"]
                r["held"] = f.asked[0].kind if f and f.asked else None; R.append(r)
                await asyncio.sleep(.2)
            S = s.state(); now = page.js("focus_()") or {}; S["box"], S["span"] = now.get("value", ""), now.get("span")
            say = " ".join(x for r in R for x in r["say"])
            try: ok = bool(t["check"](S, R, say))
            except Exception as exc: ok = False; print("CHECK", type(exc).__name__, exc)
        except Exception as exc:
            ok, S, say = False, {}, ""; print("CRASH", type(exc).__name__, exc)
        used = f.brain.usage if f else []
        shot = page.shot()
        await s.close()
    rec = dict(id=t["id"], n=n, ok=ok, thinks=A.thinks, s=round(sum(r["s"] for r in R), 1), steps=sum(r["steps"] or 0 for r in R), turns=len(R), out=sum(u.get("completion_tokens", 0) for u in used), R=R)
    with open(OUT / f"r{A.shard[0]}.jsonl", "a") as f: f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    (OUT / f"{t['id']}-{n}.log").write_text(log.getvalue() + "\nSTATE " + json.dumps({k: S.get(k) for k in ("front", "box", "span", "bought", "log")}, ensure_ascii=False))
    if not ok: (OUT / f"{t['id']}-{n}.jpg").write_bytes(shot)
    if early: print("EARLY", t["id"], "/".join(early), flush=True)
    print("ok " if ok else "BAD", t["id"], f"{rec['s']}s {rec['steps']}looks", "/".join(t["said"])[:46], "→", say[:110].replace("\n", " "), flush=True)
    return ok


async def main():
    i, k = map(int, A.shard.split("/")); want = [x for x in A.only.split(",") if x]
    done = {json.loads(l)["id"] for f in OUT.glob("r*.jsonl") for l in open(f)} if A.rest else set()  # --rest: go on with an interrupted run
    todo = [t for t in ALL if t["id"] not in done and ( not want or any(t["id"].startswith(w) for w in want))][i::k]; good = n = 0
    page = Page()
    try:
        for r in range(A.times):
            for t in todo:
                try:
                    for _ in range(3):  # while the user was speaking to Ariel this one stood still: its times mean nothing, so once more
                        await give_way.quiet(); before = give_way.waited; ok = await one(page, t, r)
                        if give_way.waited - before < .3: break
                        print("AGAIN", t["id"], flush=True)
                    good += ok
                except Exception as exc:
                    print("BROKE", t["id"], type(exc).__name__, str(exc)[:200], flush=True); page.close(); page = Page()
                n += 1
    finally: page.close()
    print(f"RESULT {good}/{n}", flush=True)
asyncio.run(main())
