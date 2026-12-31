# Rules or the model: files

- `count.py`: prints the table from the raw answers. Needs nothing but Python.
- The raw answers are in the bench, one line per task (`ok` = right, `R` = per sentence: what was said, what was answered, seconds, `held` = it asked first):
  - early version: [set1](../../../bench/results/history/oldmode-set1.jsonl), [set4](../../../bench/results/history/oldmode-set4.jsonl), [set7](../../../bench/results/history/oldmode-set7.jsonl); its wrong tasks once more with a yes after every question: [set1](../../../bench/results/history/oldmode-yes-set1.jsonl), [set4](../../../bench/results/history/oldmode-yes-set4.jsonl), [set7](../../../bench/results/history/oldmode-yes-set7.jsonl)
  - the model decides, version 27: [set1](../../../bench/results/history/27-set1.jsonl), [set4](../../../bench/results/history/27-set4.jsonl), [set7](../../../bench/results/history/27-set7.jsonl)
  - MiniSkydive, unchanged: [set1](../../../bench/results/comparison/upstream-set1.jsonl), [set4](../../../bench/results/comparison/upstream-set4.jsonl), [set7](../../../bench/results/comparison/upstream-set7.jsonl). `held` is not recorded for it.
- How to run the tasks: [bench/README.md](../../../bench/README.md).
