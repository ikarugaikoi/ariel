"""splice_vad.py <folder with clips>: two spoken clips with a pause between them. When does the voice detector say "over", and how much later does
it notice that somebody speaks again? That is the time a program would have to wait to never cut in. Writes splice.csv. No recogniser, no model
server, no sound. The clips: 16 kHz mono wav (ours were nine sentences by a synthetic voice, 24 kHz and resampled on the way)."""
import csv, itertools, sys, wave
import numpy as np
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]; sys.path.insert(0, str(ROOT / "src")); sys.dont_write_bytecode = True
from skydive_agent.audio.gain import AutoGain
from skydive_agent.audio.vad import make_vad
from skydive_agent.config import load_config
v = make_vad(load_config(str(ROOT / 'config.toml')).vad)
assert v.backend_name == 'silero'
def load(p):
    with wave.open(str(p)) as f: a = np.frombuffer(f.readframes(f.getnframes()), np.int16)
    l = np.flatnonzero(np.abs(a) > 300)
    return a[l[0]:l[-1] + 1]
clips = [load(p) for p in sorted(Path(sys.argv[1]).glob('*.wav'))]; rows = []
for gap in (300, 480, 600, 700):
    group = []
    for i, j in itertools.product(range(len(clips)), repeat=2):
        v.reset(); gain = AutoGain()
        raw = np.concatenate([np.zeros(8800, 'int16'), clips[i], np.zeros(gap * 16, 'int16'), clips[j], np.zeros(8000, 'int16')])
        t0 = 8800 + len(clips[i]); stops, starts = [], []
        for p in range(0, len(raw) - 639, 640):  # packets of 40 ms
            t = (p + 640 - t0) / 16
            for e in v.feed(gain.apply(raw[p:p + 640].tobytes(), 16000)):
                if e.kind == 'speech_end' and 0 < t <= gap + 100: stops.append(t)
                if e.kind == 'speech_start' and t > gap: starts.append(t)
            if t > gap + 800 or starts: break
        delay = (starts[0] - stops[0]) if stops and starts else (None if not stops else 9999)
        group.append(delay); rows.append([i, j, gap, *(round(x[0]) if x else '' for x in (stops, starts)), '' if delay is None else round(delay)])
    print('pause', gap, 'pairs', len(group), 'taken for the end', sum(x is not None for x in group),
          'cut off if one waits so much longer', {wait: sum(x is not None and x >= wait for x in group) for wait in (120, 200, 300, 360, 400, 440, 480, 500, 560, 640, 700)})
with open(Path(__file__).with_name('splice.csv'), 'w', newline='') as f:
    w = csv.writer(f); w.writerow(['first_clip', 'second_clip', 'pause_ms', 'detector_says_over_at_ms', 'speech_again_at_ms', 'heard_again_after_ms']); w.writerows(rows)
