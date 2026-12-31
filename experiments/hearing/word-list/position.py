"""Does the place in the list matter? position.py <list.json> <name> <clips...>: the exact model alone hears the clips (16 kHz mono wav, in all of
which <name> is said) with the name at each place of the list. PYTHON and MODEL: as in config.toml, final_python and final_model."""
import json, os, subprocess, sys, wave
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
base, name, files = json.load(open(sys.argv[1])), sys.argv[2], sys.argv[3:]
p = subprocess.Popen([os.path.expanduser(os.environ["PYTHON"]), "-B", str(ROOT / "src/skydive_agent/audio/qwen_worker.py"), os.path.expanduser(os.environ["MODEL"])], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
assert json.loads(p.stdout.readline())["ready"]
def pcm(f):
    w = wave.open(f); return bytes(8000) + w.readframes(w.getnframes()) + bytes(12800)
def hear(b, words):
    p.stdin.write(json.dumps({"bytes": len(b), "hotwords": words, "op": "draft"}).encode() + b"\n" + b); p.stdin.flush()
    return json.loads(p.stdout.readline()).get("text", "")
low = lambda s: "".join(s.lower().split())
for at in [None, *range(len(base) + 1)]:
    words = base if at is None else base[:at] + [name] + base[at:]; heard = [hear(pcm(f), words) for f in files]
    print("not in the list" if at is None else f"place {at + 1}", sum(low(name) in low(x) for x in heard), "/", len(files), sorted({x for x in heard if low(name) not in low(x)})[:4])
p.stdin.close(); p.wait()
