"""A client for the local MiniCPM-o 5.5 engine. Nothing is played, nothing on the Mac is touched: the tools only write down what was called."""
import os, asyncio, base64, io, json, pathlib, time, wave
import numpy as np, websockets
from PIL import Image
URL = "ws://127.0.0.1:19095/backend"
SR = 16000


def clip(path):
    """Any 16-bit wav as 16 kHz mono floats."""
    with wave.open(str(path)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype("float32") / 32768
        if w.getnchannels() > 1: x = x.reshape(-1, w.getnchannels()).mean(1)
        r = w.getframerate()
    if r != SR:
        n = int(len(x) * SR / r)
        if os.environ.get("ROUGH"): x = np.interp(np.arange(n) * r / SR, np.arange(len(x)), x).astype("float32")  # as in the first tests: no low-pass filter
        else:  # clean: cut off above 8 kHz
            f = np.fft.rfft(x); x = (np.fft.irfft(f[: n // 2 + 1], n) * (n / len(x))).astype("float32")
    return x


def quiet(s, level=0.0004):
    return (np.random.default_rng(1).normal(0, level, int(s * SR))).astype("float32")


def units(x):
    n = -(-len(x) // SR); x = np.concatenate([x, quiet(n - len(x) / SR + 0.001)])[: n * SR]
    return [x[i * SR:(i + 1) * SR] for i in range(n)]


def jpg(path, side=None):
    im = Image.open(path).convert("RGB")
    if side and max(im.size) > side: im.thumbnail((side, side), Image.LANCZOS)
    b = io.BytesIO(); im.save(b, "JPEG", quality=90); return base64.b64encode(b.getvalue()).decode()


def fn(name, about, /, **props):
    return {"type": "function", "function": {"name": name, "description": about, "parameters": {"type": "object", "properties": props, "required": list(props)}}}


async def session(audio, prompt, tools=(), pictures=None, slices=None, speak=False, real_time=False, answer=lambda c: {"status": "ok"}, stop=None, extra=None, typed=None):
    """Feeds `audio` second by second. Returns what the model did and in which second, and how long each second took to work through."""
    out = {"calls": [], "spoken": [], "think": [], "ms": [], "warn": [], "unit_of_input": []}
    init = {"mode": "full_duplex", "fc_duplex": bool(tools), "input_mode": "omni" if pictures else "audio", "generate_audio": speak, "use_tts": speak,
            "system": {"segments": [{"kind": "text", "text": prompt}], **({"tools": list(tools)} if tools else {})}, "config": {"decode_mode": "greedy"}}
    if not tools: init["system_prompt"] = prompt
    if extra: init.update(extra)
    t0 = time.monotonic()
    async with websockets.connect(URL, max_size=1 << 26, open_timeout=30, ping_interval=None) as ws:
        await ws.send(json.dumps({"type": "session.init", "payload": init}))
        first = json.loads(await asyncio.wait_for(ws.recv(), 120))
        if first.get("type") != "session.created": raise RuntimeError(first)
        out["init_s"] = round(time.monotonic() - t0, 2); start = time.monotonic()
        for i, u in enumerate(units(audio)):
            if real_time and (rest := start + i + 1 - time.monotonic()) > 0: await asyncio.sleep(rest)
            inp = {"input_id": f"u{i}", "sample_rate": SR, "audio": base64.b64encode(u.astype("<f4").tobytes()).decode()}
            if pictures: inp["video_frames"] = [pictures[min(i, len(pictures) - 1)]]
            if slices: inp["max_slice_nums"] = slices
            if typed and i in typed: await ws.send(json.dumps({"type": "input.standalone_event", "content": typed[i], "event_id": f"e{i}"}))
            t = time.monotonic(); await ws.send(json.dumps({"type": "input.append", "input": inp}))
            while True:
                ev = json.loads(await asyncio.wait_for(ws.recv(), 60)); k = ev.get("type", "")
                at = round(time.monotonic() - t, 3)
                if k == "response.tool_call.done":
                    c = ev.get("call") or {"error": ev.get("error"), "text": ev.get("full_text")}; c = {**c, "second": i, "after": at}
                    out["calls"].append(c)
                    await ws.send(json.dumps({"type": "input.tool_result", "tool_call_id": ev.get("tool_call_id"), "content": answer(c)}))
                elif k == "response.spoken.delta" and ev.get("steps"): out["spoken"].append([i, "".join(s.get("text", "") for s in ev["steps"])])
                elif k == "response.output.delta" and ev.get("kind") == "text": out["spoken"].append([i, ev.get("text", "")])
                elif k == "response.think.end": out["think"].append([i, ev.get("full_text", "")])
                elif k == "response.warning": out["warn"].append([i, ev.get("code"), str(ev.get("message"))[:120]])
                elif k == "response.unit.metrics": out.setdefault("metrics", []).append(ev.get("metrics") or {a: b for a, b in ev.items() if a != "type"})
                elif k == "session.closed": out["closed"] = ev; return out
                if k == "response.unit.committed" or not tools and (k == "response.done" or k == "response.output.delta" and ev.get("kind") == "listen"): break
            out["ms"].append(round((time.monotonic() - t) * 1000))
            if stop and stop(out, i): break
        try:
            await ws.send(json.dumps({"type": "session.close"}))
            await asyncio.wait_for(ws.recv(), 3)
        except Exception: pass
    return out
