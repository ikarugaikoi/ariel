# Smaller pictures

[Back to the page](../README.md#2-smaller-pictures)

- `new-picture.py`, `new-picture.txt`: how long the first look at a new picture takes, by width. Needs only a model server.
- `mixed-sizes.py`: hits at 1920 and 1280, with and without an earlier picture of another size. Its answers were not kept (57 and 45 of 60, from our notes).
- `second-look.py`, `second-look.csv`: ways to ask "where exactly?" after the first guess. One line per target and way: page, target, hit, seconds. For the program of 28 December, which is not published.
- `clicks-first-prompt.csv`: 60 targets with a long prompt that was not written for this model, by picture width.
- Whole tasks: [`bench/results/history/`](../../../bench/results/history/), `27` and `28full` = 1920, `28` and `27e1280` = 1280, `27e1600` = 1600. Again today: `SKYDIVE_LOOK_EDGE=1280` before `bench/desktop/run.py`.

The targets were words and buttons on public web pages. The pages are not included; page and target are only numbers. Bring your own: `SHOTS=<folder>` with `shots/<page>.png` and `targets.json` (see the head of `mixed-sizes.py`). `QWEN_URL`, `QWEN_KEY` and `QWEN_MODEL` name the server.
