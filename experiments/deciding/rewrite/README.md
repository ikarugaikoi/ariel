# Written anew: files

- The answers to the 499 tasks are in [bench/results/rewritten/](../../../bench/results/rewritten/), one line per task, `before-` and `after-`; the table is in [docs/benchmarks.md](../../../docs/benchmarks.md#written-anew-31-december).
- `random-sessions.py`: speaks, coughs, says yes and no, presses Esc, mutes, types and moves the mouse at random moments, against the real program with a made-up app, ear and model, and looks whether a rule was broken (nothing is paid without a yes, nothing is done after it was called off, the next request always works …). A seed gives the same events again, though not to the millisecond. From the repository's root:
  `PYTHONPATH=src:. .venv/bin/python experiments/deciding/rewrite/random-sessions.py 0 36`
  It is kept as it was on 31 December, 10:18, and uses the made-up app of `tests/test_session.py`. We have not run it with the published version: since then the quick look while waiting (`glance`) takes two more arguments, which the made-up model here does not know yet.
- `record-requests.py`, `compare-requests.py`: 21 made-up situations with fixed answers of the model; every request that Ariel sends in them is written down for two versions and compared letter by letter. Needs Chrome, no model.
