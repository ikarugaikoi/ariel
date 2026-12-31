# Limits for the memory

[Back to the page](../README.md#8-limits-for-the-memory)

- `speed.py`: one long conversation, four others, the first again, two at once, one very long question. Text only, made of random words. In each a number has to be remembered.
- `splash-32gb.csv`: its results with the old limit, with the new one, and once more with the same words, which the server then still knew.
- `million.py`, `million.txt`: one request of almost a million tokens with two numbers hidden in it.
- `tasks.csv`: whole jobs on the made-up desktop with both limits, a day apart; the version of Ariel was not quite the same.

**"Counted right" is misleading in the first two runs.** Where it says wrong (4 requests, then 20), the answer had been cut off after four of the five digits, because we allowed too few tokens; the digits that are there are right. The times are not affected.

The limit: `--max-memory` of Splash in bytes, for us 34359738368. There is no script for the speech model; the line is `mx.set_cache_limit(2 << 30)` in `src/skydive_agent/audio/qwen_worker.py`.
