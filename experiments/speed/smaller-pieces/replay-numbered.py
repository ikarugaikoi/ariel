"""replay-numbered.py [say-where] [most=0.4]: every picture has a number; what has changed is given as a piece in its own size, and coordinates
are meant in the newest picture unless `pic` names another. The answer is converted back to the whole screen and compared with the recorded one.
(The other version we tried: `pic` must always be given.) replay.py whole has to be run before: it is the control."""
import asyncio, copy, io, json, statistics as st, sys, httpx, collections
from PIL import Image
sys.argv = [sys.argv[0], "numbered", *sys.argv[1:]]; WHERE = "say-where" in sys.argv; MOST = next((float(a[5:]) for a in sys.argv if a.startswith("most=")), .4)
src = open("replay.py").read().split("async def main")[0].replace('(sys.argv[2:] or ["baseline"])[0]', '"baseline"'); exec(src)
PIC = {"type": "integer", "description": "平时不写。要点的东西不在最新那张图里时才写：它在图几里，坐标就照那张图给"}
def tools(T):
    T = copy.deepcopy(T)
    for t in T:
        p = t["function"]["parameters"]["properties"]
        if "x" in p or "x1" in p: p["pic"] = PIC
    return T
def dress2(body):
    out, last, n, frames = [], None, 0, {}
    for m in body["messages"]:
        if m["role"] == "system":
            s = m["content"]; i = s.rindex("\n- 坐标是"); out.append({**m, "content": s[:i] + "\n- 每张图前面写着它的号码。坐标是最新那张图里的相对值，0 到 1000：图的左上角 0,0，右下角 1000,1000。\n- 做完一步以后，只给你看屏幕上变了的那一块，没变的不再给，还和前面的图一样。要点的东西在最新的图里，就照最新的图给坐标；不在最新的图里，就照有它的那张图给坐标，并用 pic 写上那张图的号码。"}); continue
        if m["role"] == "assistant" and m.get("tool_calls"):
            m = copy.deepcopy(m)
            for c in m["tool_calls"]:
                a = json.loads(c["function"]["arguments"] or "{}")
                pts = [(a[x], a[y]) for x, y in (("x", "y"), ("x1", "y1"), ("x2", "y2")) if x in a and y in a]
                if pts and n:
                    full = max(k for k, v in frames.items() if v[2] - v[0] == v[4] and v[3] - v[1] == v[5]); L, T_, R_, B_, W_, H_ = frames[n]
                    inside = all(L <= px / 1000 * W_ <= R_ and T_ <= py / 1000 * H_ <= B_ for px, py in pts)
                    if n != full and inside:
                        for x, y in (("x", "y"), ("x1", "y1"), ("x2", "y2")):
                            if x in a and y in a: a[x], a[y] = round((a[x] / 1000 * W_ - L) / (R_ - L) * 1000), round((a[y] / 1000 * H_ - T_) / (B_ - T_) * 1000)
                    elif n != full: a["pic"] = full
                    c["function"]["arguments"] = json.dumps(a, ensure_ascii=False)
            out.append(m); continue
        pic = isinstance(m.get("content"), list) and next((p["image_url"]["url"][8:] for p in m["content"] if p["type"] == "image_url"), None)
        if not pic: out.append(m); continue
        now = G(pic); rest = [p for p in m["content"] if p["type"] == "text"]; w, h = Image.open(io.BytesIO(now)).size; tx = lambda s: {"type": "text", "text": s}
        what = changes.changed(last, now) if last else None
        if last is None: n += 1; frames[n] = (0, 0, w, h, w, h); parts = [tx(f"图{n}（整个屏幕）："), url(now), *rest]
        elif what == []: parts = [tx("（现在的屏幕：什么都没变，和前面的图一样。）")]
        elif what is None or what[1] > MOST: n += 1; frames[n] = (0, 0, w, h, w, h); parts = [tx(f"图{n}（现在的整个屏幕）："), url(now)]
        else:
            n += 1; b = what[0]; frames[n] = (*b, w, h); at = f"，在屏幕的横 {b[0]*1000//w} 到 {b[2]*1000//w}、竖 {b[1]*1000//h} 到 {b[3]*1000//h}" if WHERE else ""
            parts = [tx(f"图{n}（现在的屏幕只有这一块变了{at}，别的地方都没变）："), url(changes.crop(now, b))]
        last = now; out.append({**m, "content": parts})
    return {**body, "messages": out, "tools": tools(body["tools"])}, frames
def back(cs, frames):
    out, used = [], []
    for n, a in cs:
        a = dict(a); p = a.pop("pic", None); used.append(p); l, t, r, b, w, h = frames.get(p) or frames[max(frames)]
        for x, y in (("x", "y"), ("x1", "y1"), ("x2", "y2")):
            if x in a and y in a: a[x], a[y] = round((l + float(a[x]) / 1000 * (r - l)) / w * 1000), round((t + float(a[y]) / 1000 * (b - t)) / h * 1000)
        out.append((n, a))
    return out, used
async def main():
    R = [json.loads(l) for f in sorted(glob.glob(f"{REC}/baseline/*.jsonl")) for l in open(f)]; R = [r for r in R if r["kind"] == "step" and sum(isinstance(m.get("content"), list) and any(p["type"] == "image_url" for p in m["content"]) for m in r["body"]["messages"]) > 1]
    C = [json.loads(l) for l in open("replay-whole.jsonl")]; T1 = []; F = []; D = collections.Counter(); N = 0; tag = "".join(sys.argv[2:]) or "newest"; out = open(f"replay-numbered-{tag}.jsonl", "w"); U = collections.Counter()
    async with httpx.AsyncClient() as c:
        ask = lambda b: c.post(API + "/v1/chat/completions", headers=H, json=b, timeout=60)
        for r, k in zip(R, C):
            b, frames = dress2(r["body"]); cut = max(i for i, m in enumerate(b["messages"]) if m["role"] == "assistant"); await ask({**b, "messages": b["messages"][:cut], "max_tokens": 1})
            w = give_way.waited; a = (await ask(b)).json(); u, m = a["usage"], a["choices"][0]["message"]; cs, used = back(calls(m), frames); d = same(calls(r["message"]), cs); D[d] += 1
            for (n, x), p in zip(cs, used):
                if "x" in x or "x1" in x: U["none" if p is None else "newest" if p == max(frames) else "older"] += 1
            if give_way.waited == w: T1.append(u["total_time"]); F.append(u["time_to_first_token"])
            print(json.dumps(dict(diff=d, control=k["diff"], was=calls(r["message"]) or r["message"].get("content"), now=cs or m.get("content"), raw=calls(m), frames=frames, think=m.get("reasoning_content"), usage=u), ensure_ascii=False), file=out, flush=True)
    print(f"{tag}: {len(R)} steps, same {D['']} (control {sum(not k['diff'] for k in C)}) {dict(D)} | {st.mean(T1):.2f}s, first word {st.mean(F):.2f}s | which picture {dict(U)}")
asyncio.run(main())
