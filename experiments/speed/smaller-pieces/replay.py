"""replay.py <way> [name of the recording]: every recorded step is asked again with the picture given in another way (see changes.py). Is the answer the same, and how much faster?

The recordings come from ../step-times/record.py. QWEN_URL, QWEN_KEY: the model server."""
import asyncio, base64, glob, json, os, statistics as st, sys, httpx, re
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[3] / "bench/desktop")); import give_way; give_way.on()
API = os.environ.get("QWEN_URL", "http://127.0.0.1:8000"); REC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../step-times/recorded")
import changes
how, name = sys.argv[1], (sys.argv[2:] or ["baseline"])[0]; H = {"Authorization": "Bearer " + os.environ.get("QWEN_KEY", "")}
G = lambda n: open(f"{REC}/{name}/pictures/{n}.jpg", "rb").read(); url = lambda b: {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(b).decode()}}
def dress(body, how):
    last, out = None, []
    for m in body["messages"]:
        if not isinstance(m.get("content"), list): out.append(m); continue
        pic = next((p["image_url"]["url"][8:] for p in m["content"] if p["type"] == "image_url"), None); rest = [p for p in m["content"] if p["type"] == "text"]
        if pic is None: out.append(m); continue
        now = G(pic)
        if last is None: parts = [url(now), *rest]
        else: parts = [x for p, words in changes.show(last, now, how) for x in ([url(p)] if p else []) + [{"type": "text", "text": words}]]
        last = now; out.append({**m, "content": parts})
    return {**body, "messages": out}
calls = lambda m: [(c["function"]["name"], json.loads(c["function"]["arguments"] or "{}")) for c in m.get("tool_calls") or []]
def same(a, b):
    if [x[0] for x in a] != [x[0] for x in b]: return "other tool"
    for (n, x), (_, y) in zip(a, b):
        for k in ("x", "y", "x1", "y1", "x2", "y2"):
            if (k in x) != (k in y): return "place given or not"
            if k in x and abs(float(x[k]) - float(y[k])) > 15: return "other place"
        for k in ("text", "keys", "name", "url", "direction", "enter"):
            if x.get(k) != y.get(k): return k
    return ""
async def main():
    R = [json.loads(l) for f in sorted(glob.glob(f"{REC}/{name}/*.jsonl")) for l in open(f)]; R = [r for r in R if r["kind"] == "step" and sum(isinstance(m.get("content"), list) and any(p["type"] == "image_url" for p in m["content"]) for m in r["body"]["messages"]) > 1]
    T0 = []; T1 = []; F = []; bad = []; out = open(f"replay-{how}.jsonl", "w")
    async with httpx.AsyncClient() as c:
        ask = lambda b: c.post(API + "/v1/chat/completions", headers=H, json=b, timeout=60)
        for r in R:
            b = dress(r["body"], how); cut = max(i for i, m in enumerate(b["messages"]) if m["role"] == "assistant"); warm = {**b, "messages": b["messages"][:cut], "max_tokens": 1}; await ask(warm)
            w = give_way.waited; a = (await ask(b)).json(); u, m = a["usage"], a["choices"][0]["message"]; d = same(calls(r["message"]), calls(m))
            if give_way.waited == w: T0.append(r["end"]); T1.append(u["total_time"]); F.append(u["time_to_first_token"])
            if d: bad.append((d, calls(r["message"]) or r["message"].get("content") or "", calls(m) or m.get("content") or ""))
            print(json.dumps(dict(diff=d, was=r["message"], now=m, usage=u, at=r["at"]), ensure_ascii=False), file=out, flush=True)
    print(f"{how}: {len(R)} steps, same {len(R)-len(bad)} | was {st.mean(T0):.2f}s now {st.mean(T1):.2f}s, first word {st.mean(F):.2f}s")
    for x in bad[:14]: print("  ", x[0], "|", str(x[1])[:130], "=>", str(x[2])[:130])
asyncio.run(main())
