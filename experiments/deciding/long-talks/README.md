# Long talks: files

- `plan.md`: what was to be measured, written before the first run. `report.md`: what came out.
- `gen.py`: makes a talk out of a seed: `gen(seed)` gives the desktop's starting state and about 49 sentences with their checks. `python gen.py` prints one.
- `talk.py`: runs one talk in one of the four ways on the made-up desktop (`bench/desktop`). It needs Chrome, the model server and Ariel's version of 30 December, morning (commit `f6f1d80`); the published version has another memory, so it does not run with that one.
- `scores.csv`: one line per sentence, 46 talks × 49 sentences × 4 ways. `scores-later.csv`: eight new talks with the change built in; `late` = after 147 sentences of other talks.
- `analyze.py [-v]`: prints every number of the report from the two tables. Needs nothing but Python.

Columns: `seed`, `place` (0 to 48; with `gen.py` they give the sentence itself), `kind` (what it needs from before, see `gen.py`), `thread`, `question` (1 = a question), `way`, `answer` (`right`; `admits` = wrong, but it says that it did not find, know or manage it; `claims` = wrong and said as if right, sorted by a list of words), `seconds`, `steps`, `looks` (requests to the model), `tokens_out`, `prompt` (tokens of the first request), `first_thought` (1 = the first answer began with a thought), `full` (1 = it thought until the limit of 2,500 tokens).

What Ariel answered word for word is left out to keep the folder small.
