# The caret, and the word "send": files

- The 34 caret tasks are in the bench: [set9.py](../../../bench/desktop/set9.py). Their results from the version written anew: [before](../../../bench/results/rewritten/before-set9.jsonl), [after](../../../bench/results/rewritten/after-set9.jsonl).
- `set10.py`: 24 tasks, 12 that must only be written and 12 with the word "send". `setx.py`: nine tasks that must stay as they are.
- `results.csv`: one line per run of a task: `part` (`caret`, `send`, `others`, `everyday` = `set4` to `set6`), `version`, `set`, `task`, `right`, `seconds`, `steps`. `count.py` prints the tables; it needs nothing but Python.

To run a set with the published version (needs Chrome and the model server, see [bench/README.md](../../../bench/README.md)):

```bash
cd bench/desktop
PYTHONPATH=../../experiments/deciding/caret-and-send-word ../../.venv/bin/python run.py try1-set10 --set set10
```

`set9` and `set10` must be run without `--after`: with it the bench itself says "send it" when something was written and not sent.
