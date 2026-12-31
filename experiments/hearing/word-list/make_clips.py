"""Makes the clips with macOS's own voices, into wav/. ONE AT A TIME, on purpose: we ran hundreds of `say` processes, four at once, and macOS's
audio service hung (100 % of a core, no sound anywhere). Watch `coreaudiod` while it runs, and keep the clips."""
import subprocess, os, time
from items import ITEMS
V = {2: ("Tingting", 190), 3: ("Meijia", 210)}
os.makedirs("wav", exist_ok=True)
for i, text, _ in ITEMS:
    for v in V:
        f = f"wav/{i}_v{v}.wav"
        if os.path.exists(f) and os.path.getsize(f) > 12000: continue
        subprocess.run(["say", "-v", V[v][0], "-r", str(V[v][1]), "-o", f, "--data-format=LEI16@22050", text.rstrip("。")], check=True, timeout=30); time.sleep(.5)
