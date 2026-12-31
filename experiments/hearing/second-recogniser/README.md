# second-recogniser

| File | What it is |
|---|---|
| `two-models.csv` | 12 sentences, each at normal loudness and 45 dB quieter: what was said, what the quick model (SenseVoice) wrote, what stood there with the exact one (Qwen3-ASR 1.7B, 8 bit) behind it, whether that is right (punctuation and case do not count), and the time when both work one after the other or at once |
| `draft-then-verify.csv` | 20 sentences: length in tokens, how many of the draft were kept, time for the whole text, the draft, the check (ms), same text or not |
| `two_models.py` | the first test, for clips of your own |
| `draft_then_verify.py` | the second; runs in the separate Python environment of the exact model |

The clips (synthetic voices) are left out, and three sentences are blanked out. Both scripts were fitted to the present program and to `.wav` files afterwards and have not been run again since. In the program the same idea is in `src/skydive_agent/audio/qwen_worker.py` (`greedy`).
