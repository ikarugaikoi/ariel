"""record.py <name> <arguments of bench/desktop/run.py…>: does the made-up jobs as usual and writes down every request to the model, its answer and its
times (recorded/<name>/). Every answer is received as it is written, to tell apart reading (up to the first word), thinking and writing."""
import asyncio, base64, hashlib, json, os, pathlib, sys, time, runpy
HERE = pathlib.Path(__file__).resolve().parent; T = HERE.parents[2] / "bench/desktop"; os.chdir(T); sys.path.insert(0, str(T))
OUT = HERE / "recorded" / sys.argv[1]; (OUT / "pictures").mkdir(parents=True, exist_ok=True)
import httpx
plain = httpx.AsyncClient.send
def strip(o):
    if isinstance(o, str) and o.startswith("data:image"):
        b = base64.b64decode(o.split(",", 1)[1]); n = hashlib.sha1(b).hexdigest()[:16]; p = OUT / "pictures" / f"{n}.jpg"
        if not p.exists(): p.write_bytes(b)
        return "picture:" + n
    if isinstance(o, list): return [strip(x) for x in o]
    if isinstance(o, dict): return {k: strip(v) for k, v in o.items()}
    return o
async def send(self, request, **k):
    if "/chat/completions" not in str(request.url): return await plain(self, request, **k)
    body = json.loads(request.content); ask = {**body, "stream": True, "stream_options": {"include_usage": True}}
    req = httpx.Request("POST", request.url, headers={h: v for h, v in request.headers.items() if h.lower() not in ("content-length",)}, json=ask, extensions=request.extensions)
    t0 = time.monotonic(); r = await plain(self, req, stream=True); first = think = say = None; text = thought = ""; calls = {}; usage = {}; fin = None; parts = []
    if r.status_code != 200: await r.aread(); return httpx.Response(r.status_code, content=r.content, request=request)
    async for line in r.aiter_lines():
        if not line.startswith("data:") or line.strip() == "data: [DONE]": continue
        d = json.loads(line[5:]); now = time.monotonic() - t0; usage = d.get("usage") or usage
        for c in d.get("choices") or []:
            x = c.get("delta") or {}; fin = c.get("finish_reason") or fin; th = x.get("reasoning_content") or x.get("reasoning")
            if th or x.get("content") or x.get("tool_calls"): first = first or now
            if th: thought += th; think = now
            if x.get("content"): text += x["content"]; say = say or now
            for tc in x.get("tool_calls") or []:
                say = say or now; e = calls.setdefault(tc.get("index", 0), {"id": None, "type": "function", "function": {"name": "", "arguments": ""}}); e["id"] = tc.get("id") or e["id"]; f = tc.get("function") or {}; e["function"]["name"] += f.get("name") or ""; e["function"]["arguments"] += f.get("arguments") or ""
    end = time.monotonic() - t0; await r.aclose(); msg = {"role": "assistant", "content": text or None, "reasoning_content": thought or None, **({"tool_calls": [calls[i] for i in sorted(calls)]} if calls else {})}
    kind = "step" if body.get("tools") and body["max_tokens"] > 1 else "read" if body.get("tools") else "short"
    with open(OUT / f"{os.getpid()}.jsonl", "a") as f: f.write(json.dumps(dict(at=time.time(), kind=kind, first=first, thought_till=think, say=say, end=end, usage=usage, fin=fin, message=msg, body=strip(body)), ensure_ascii=False) + "\n")
    return httpx.Response(200, json={"choices": [{"message": msg, "finish_reason": fin}], "usage": usage}, request=request)
httpx.AsyncClient.send = send      # give_way wraps this one
sys.argv = ["run.py", *sys.argv[1:]]; runpy.run_path(str(T / "run.py"), run_name="__main__")
