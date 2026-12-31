# MiniCPM-o 5.5: scripts and data

The engine is OpenBMB's `llama.cpp-omni`, revision `de250a9`, with their Q4_K_M weights (23 GB).

- [how-to-evaluate-the-next-model.md](how-to-evaluate-the-next-model.md): what we would do again, and what was a waste. Start here if you test another model.
- `first-test/`: `ears.csv` and `eyes.csv`, every answer for each way of asking. Pages and targets are numbered as in [prompt-length](../prompt-length/).
- `start/`: the plain versions. `engine.sh` starts the engine (`CAP=9` gives nine tiles instead of one; this matters most), `ears.py` and `eyes.py` ask, `score.py` marks, `ruler.py` moves one button over an empty picture to see whether the coordinates are bent, `qwen_eyes.py` asks Qwen4 the same.
- `squeezed/`: the improved version, written by GPT-6.3 Astra. `run.sh ears|eyes`. `main.py` is the start; `hearing.py`, `gate.py`, `conversation.py` are the ears; `screen.py`, `multiview.py`, `layout.py` the eyes; `helped.py`, `readscreen.py`, `glyph.py` the text finder. It needs `engine.patch` (for the revision above; the engine is under the MIT licence, `engine-LICENSE.txt`) and two small programs built first:
  `clang -O3 -dynamiclib -framework CoreText -framework CoreGraphics -framework CoreFoundation -o glyphs.dylib glyph.c` and `swiftc -parse-as-library -O -o screenread screenread.swift`.
- `exam/`: `ears.csv` (122 clips) and `eyes.csv` (140 places) of the hidden exam, before and after, with Qwen4 for the eyes; pages as in [click-form](../click-form/). `look_for_cheating.py` searches a finished program for the questions.

`ears.py` and `eyes.py` take `[{"file": "a.wav"}]` and `[{"page": "p", "t": "the words to click"}]`; `score.py` also wants `said`, `act`, `kind`, `key`, or the box `b`. The clips were made with two computer voices from macOS. The names of apps and the longer sentences are left out of the tables, as is everything about the real voice but its totals. Nothing here plays a sound or clicks on anything.
