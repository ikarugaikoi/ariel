"""What the exams here share: the model as Ariel asks it, with other words put in (wordings.py), giving way to the user"""
import asyncio, copy, json, os, re, sys
from pathlib import Path
H = Path(__file__).resolve().parent; ROOT = H.parents[2]; SRC = Path(os.environ.get("SRC") or ROOT / "src"); sys.dont_write_bytecode = True
sys.path[:0] = [str(SRC), str(ROOT / "bench/desktop"), str(H)]
import give_way; give_way.on()
from skydive_agent.agent import brain as BR
from skydive_agent.config import load_config
from skydive_agent.llm.client import LLM
import wordings as G
cfg = load_config(str(SRC.parent / "config.toml")); cfg.llm.dialect, cfg.llm.base_url, cfg.llm.model = "qwen4", "http://127.0.0.1:8000/v1", "Qwen4-35B-A3B-GSQ-RCO-IQ3_S"
assert BR.SYSTEM.count(G.RULE_NOW) == 1  # the published version has the wording that won; here the one before is put back
SYSTEM, TOOLS = BR.SYSTEM.replace(G.RULE_NOW, G.RULE_BEFORE), copy.deepcopy(BR.TOOLS)


def wear(name):
    """The words of this variant: VARIANTS[name] = {"system": [(old, new)], "text": what the tool `type` says of its text, "tail": behind the user's words}"""
    v = G.VARIANTS[name]; s, tools = SYSTEM, copy.deepcopy(TOOLS)
    for a, b in v.get("system", []): assert s.count(a) == 1, a[:40]; s = s.replace(a, b)
    for t in tools:
        if t["name"] == "type" and "text" in v: t["parameters"]["properties"]["text"]["description"] = v["text"]
    BR.SYSTEM, BR.TOOLS = s, tools; return v


brain = BR.Brain(LLM(cfg.llm)); gate = asyncio.Semaphore(3)
async def ask(image, words, size=(1920, 1080)):
    async with gate: return await brain.ask([BR.Turn("user", words, image, size)])
