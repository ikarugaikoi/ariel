# Think while the user is still speaking

[Back to the page](../README.md#4-think-while-the-user-is-still-speaking)

- `now.jsonl`, `ahead.jsonl`: the version before and the one that thinks ahead, one task a line. `run`: `four at once` (331 tasks) or `alone` (26 tasks of `set5`). `ok`: right or not. In `R`, one entry per sentence: `sentence` = the same number, the same words; `act` = seconds from the last word to the first action, `null` if it only answered; `s` = until everything is done; `draft_right` = the last draft had the same words as the finished sentence.
- `compare.py`: works out the numbers of the page, and lists the tasks that only one of the two got right.
- `one-round.sh`: how a round was run.

What was said and answered is left out here; the tasks are in [`bench/desktop/`](../../../bench/desktop/). To do it again: two copies of this repository, `think_ahead = false` in the `config.toml` of one, `OLD` and `NEW` = their `src` folders. `TIMED=1` gives the words at the speed of speech.
