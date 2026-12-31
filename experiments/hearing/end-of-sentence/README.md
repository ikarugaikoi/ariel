# end-of-sentence

| File | What it is |
|---|---|
| `waits.csv` | 127 made-up requests and fragments, and how many ms Ariel waits after each on top of the 320 ms of the voice detector (worked out with the version in this repository) |
| `policy.py` | the same rules crossed with pauses: how often is somebody cut off? No model needed: `../../../.venv/bin/python policy.py 100,300,600,900` |
| `splice.csv` | nine clips, each followed by each, with a pause of 300, 480, 600 or 700 ms: when the detector says "over", when it notices speech again, and the time between the two |
| `splice_vad.py` | makes that table from clips of your own |

`splice_vad.py` was fitted to the present program (it reads 16 kHz now) and has not been run again since. The clips and the 23 real pauses are not here. In `waits.csv` three sentences are blanked out.
