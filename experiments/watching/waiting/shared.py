"""What the exams share: the model as Ariel asks it, with other words put in (variants.py), giving way to the user"""
import asyncio, base64, copy, json, os, re, sys
from pathlib import Path
H = Path(__file__).resolve().parent; ROOT = H.parents[2]; SRC = Path(os.environ.get("SRC") or ROOT / "src")
sys.path[:0] = [str(SRC), str(ROOT / "bench/desktop"), str(H)]
import give_way; give_way.on()
from skydive_agent.agent import brain as BR
from skydive_agent.config import load_config
from skydive_agent.llm.client import LLM
import variants as G
cfg = load_config(str(SRC.parent / "config.toml"))  # the model that is set there
SYSTEM, TOOLS = BR.SYSTEM, copy.deepcopy(BR.TOOLS)
ALL = json.load(open(H / "cases.json"))
pic = lambda i, k: (H / "pages" / f"{i}-{k}.jpg").read_bytes()  # draw.py makes them


def wear(name):
    """The words of this variant"""
    v = G.VARIANTS[name]; tools = copy.deepcopy(TOOLS)
    for t in tools:
        if t["name"] == "wait" and "until" in v: t["parameters"]["properties"]["until"]["description"] = v["until"]
    BR.TOOLS = tools


brain = BR.Brain(LLM(cfg.llm)); gate = asyncio.Semaphore(3)
async def ask(image, words, size=(1920, 1080)):
    async with gate: return await brain.ask([BR.Turn("user", words, image, size)])
