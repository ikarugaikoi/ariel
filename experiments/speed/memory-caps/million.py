"""One request of almost 1M tokens, then a short one and the memory after it."""
import random, subprocess, sys, time
sys.argv = ["x", "/dev/null", "1"]
src = open("speed.py").read().split("R = {}")[0]; exec(src)
rng = random.Random(77); half = text(rng, 500000); a = ask([{"role": "user", "content": "第一个暗号是 48213。" + half + " 第二个暗号是 90517。" + text(rng, 500000) + "\n只回答：两个暗号分别是多少？"}], 40)
print("1M:", a, flush=True)
fp = lambda: subprocess.run("footprint $(pgrep -f 'engine/splash serve-native') | sed -n 2p; memory_pressure | tail -1; sysctl -n vm.swapusage", shell=True, capture_output=True, text=True).stdout
print(fp()); print("short one after it:", ask([{"role": "user", "content": "回答：好"}]))
