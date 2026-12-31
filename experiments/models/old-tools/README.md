# Test programs of 28 and 29 December

They belong to the Ariel of that time, before it was written anew, which is not published: they are here to be read. They needed a model server, touch nothing on the Mac and make no sound.

- [`work.py`](../../speed/second-speed-up/work.py)` [seed]` (it lies with the speed tests): 12 everyday jobs on a small drawn Mac (settings, a news page), with the real program and the real model. Pages answer late, some controls have no name, as in real life. `SET=2` gives other jobs, with a music player. Used in [glimmer](../glimmer/) and [haiku](../haiku/). `ARIEL_LOG=<log of an Ariel in use>` makes it wait while that one works; without it, it does not look.
- `describe_bench.py now 60 700`: 60 clicks by description on drawn lists ("the cheapest one", "the one below the chosen one").
- `clicks_by_name.py`: 56 clicks by name on web pages. `BENCH=<folder>` made by [collect_targets.py](../prompt-length/collect_targets.py). 60 targets without the 4 that are examples in the prompt; skip that line if your pages are others. For Claude it was run with four questions at a time.

Another model: `SKYDIVE_API_BASE_URL`, `SKYDIVE_MODEL`, `SKYDIVE_DS_DIALECT`, as in [run_both.sh](../glimmer/run_both.sh) and [run_jobs.sh](../haiku/run_jobs.sh).
