"""One look at a new picture: time to the first word and to the end, tokens. Every picture is new, or the server would know it already.

QWEN_URL, QWEN_KEY, QWEN_MODEL: the model server. (Measured beside a second model, which is left out here.)"""
import base64, io, json, os, random, statistics as st, sys, time, urllib.request
from PIL import Image, ImageDraw
key = {}
def pic(w, h, r):
    im = Image.new("RGB", (w, h), (245, 246, 248)); d = ImageDraw.Draw(im)
    for k in range(24): x, y = r.randrange(w - 200), r.randrange(h - 40); d.rectangle((x, y, x + r.randrange(80, 200), y + 32), fill=tuple(r.randrange(120, 256) for _ in range(3)))
    b = r.randrange(80, w - 240), r.randrange(80, h - 90); d.rectangle((*b, b[0] + 160, b[1] + 54), fill=(200, 30, 30)); f = io.BytesIO(); im.save(f, "JPEG", quality=80); return base64.b64encode(f.getvalue()).decode(), b
def ask(url, model, b64, **kw):
    body = dict(model=model, stream=True, stream_options=dict(include_usage=True), max_tokens=60, temperature=.1, chat_template_kwargs={"enable_thinking": False}, messages=[
        {"role": "system", "content": "You control a Mac. Answer with exactly one line: click X Y, coordinates normalized 0..1000 over the whole picture."},
        {"role": "user", "content": [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + b64}}, {"type": "text", "text": "Click the centre of the big dark red box."}]}], **kw)
    q = urllib.request.Request(url + "/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json", **key.get(url, {})}); t = time.perf_counter(); first = None; out = think = ""; use = {}
    with urllib.request.urlopen(q, timeout=120) as a:
        for l in a:
            if not l.startswith(b"data: ") or b"[DONE]" in l: continue
            j = json.loads(l[6:]); use = j.get("usage") or use
            for c in j.get("choices", []):
                D = c["delta"]; think += D.get("reasoning_content") or D.get("reasoning") or ""
                if D.get("content") or D.get("reasoning_content") or D.get("reasoning"): first = first or time.perf_counter() - t
                out += D.get("content") or ""
    return first, time.perf_counter() - t, out.strip(), len(think), use.get("prompt_tokens"), use.get("completion_tokens")
if __name__ == "__main__":
    Q = os.environ.get("QWEN_URL", "http://127.0.0.1:8000") + "/v1"; key[Q] = {"Authorization": "Bearer " + os.environ.get("QWEN_KEY", "")}
    r = random.Random(time.time())
    for w, h in ((960, 540), (1280, 720), (1920, 1080)):
        for name, u, m in (("Qwen4", Q, os.environ.get("QWEN_MODEL", "Qwen4-35B-A3B-GSQ-RCO-IQ3_S")),):
            R = []; ok = 0
            for k in range(8):
                b64, b = pic(w, h, r); a = ask(u, m, b64); R.append(a); n = [int(x) for x in a[2].replace(",", " ").split() if x.isdigit()][:2]
                ok += len(n) == 2 and b[0] <= n[0] * w / 1000 <= b[0] + 160 and b[1] <= n[1] * h / 1000 <= b[1] + 54
            print(f"{w:5} {name:8} first {st.median(x[0] for x in R[2:]):.2f}s  end {st.median(x[1] for x in R[2:]):.2f}s  right {ok}/8  prompt {R[-1][4]}  out {R[-1][5]}  thinking {max(x[3] for x in R)}  e.g. {R[-1][2][:40]!r}", flush=True)
