# Listen, look and plan at the same time

[Back to the page](../README.md#1-listen-look-and-plan-at-the-same-time)

- `latency.py` streams ten spoken requests to the real program, with the real speech models and the real local model, and plays the Mac itself: a made-up chat window and a web page. `STILL=1` keeps the desk motionless; otherwise a clock, a figure and a list move on it.
- `other-runs.csv`: the runs behind the table. One line per request: right (1) or not, and seconds. `caption` = begins to speak until the first live words; `lag` = between two updates of them; `text` = last sound until the finished sentence; `act` = last sound until the first action; `total` = until everything is done.
- The two main runs, three rounds each on the moving desk, are in [`bench/results/latency/`](../../../bench/results/latency/) (`before.json`, `after.json`).

**It cannot be run as it is.** It belongs to the program of 27 December, which was never published. It also needs `shots/page-1.png` and `targets.json` (`[{"page": "page-1", "t": words on the page, "b": [left, top, right, bottom]}]`); ours showed a real web page. macOS `say` writes the spoken sentences to `audio/` the first time.
