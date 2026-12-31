"""Ariel's tools in the form Agent-Venus was trained on: Click(point=[x, y]), 0..999. Only for the bench (bench/desktop): run_set.sh imports it before run.py. Names and places in its form. Everything with a place is turned round on the way out and back on the way in."""
import copy, json
from skydive_agent.llm.client import LLM
NAMES = {"click": "Click", "type": "Type", "caret": "Caret", "scroll": "Scroll", "drag": "Drag", "wait": "Wait"}; BACK = {v: k for k, v in NAMES.items()}
P = {"type": "array", "items": {"type": "number", "minimum": 0, "maximum": 999}, "minItems": 2, "maxItems": 2, "description": "[x, y] on the full screenshot, normalized to 0..999 inclusive."}
PAIRS = (("x", "y", "point"), ("x1", "y1", "start"), ("x2", "y2", "end"))


def tool(t):
    f = copy.deepcopy(t["function"]); q = f["parameters"]; ps, need = q["properties"], q["required"]; new = {}
    for k, v in ps.items():
        pair = next((p for p in PAIRS if k in p[:2]), None)
        if pair is None: new[k] = v
        elif k == pair[0]: new[pair[2]] = P
    q["properties"] = new; q["required"] = [n for n in dict.fromkeys(next((p[2] for p in PAIRS if k in p[:2]), k) for k in need)]
    f["name"] = NAMES.get(f["name"], f["name"]); f["description"] = words(f["description"]); return {"type": "function", "function": f}


def words(s):
    return s.replace("type 可以带上框的位置", "Type 可以带上框的位置").replace("用 type 的 replace", "用 Type 的 replace").replace("给了 x、y", "给了 point").replace("那一下 click", "那一下 Click").replace(
        "坐标是 0 到 1000 的相对值：左上角 0,0，右下角 1000,1000。", "坐标是 0 到 999 的相对值，写成 [x, y]：左上角 [0, 0]，右下角 [999, 999]。")


def there(name, a):
    a = dict(a); out = {}
    for x, y, p in PAIRS:
        if x in a and y in a: out[p] = [round(min(999, float(a.pop(x)) * .999)), round(min(999, float(a.pop(y)) * .999))]
    return NAMES.get(name, name), {**out, **a}


def back(name, a):
    a = dict(a)
    for x, y, p in PAIRS:
        v = a.pop(p, None)
        if isinstance(v, str):
            try: v = json.loads(v)
            except ValueError: v = None
        if isinstance(v, (list, tuple)) and len(v) >= 2: a[x], a[y] = float(v[0]) / .999, float(v[1]) / .999
    return BACK.get(name, name), a


chat = LLM.chat
async def translated(self, cfg, body, *more, **k):
    if body.get("tools"):
        body = {**body, "tools": [tool(t) for t in body["tools"]], "messages": copy.deepcopy(body["messages"])}
        for m in body["messages"]:
            if m["role"] == "system": m["content"] = words(m["content"])
            for c in m.get("tool_calls") or []:
                n, a = there(c["function"]["name"], json.loads(c["function"]["arguments"] or "{}")); c["function"] = {"name": n, "arguments": json.dumps(a, ensure_ascii=False)}
    r = await chat(self, cfg, body, *more, **k)
    if body.get("tools"):
        for c in r["choices"][0]["message"].get("tool_calls") or []:
            try: n, a = back(c["function"]["name"], json.loads(c["function"]["arguments"] or "{}"))
            except (ValueError, TypeError): continue
            c["function"] = {"name": n, "arguments": json.dumps(a, ensure_ascii=False)}
    return r
LLM.chat = translated
