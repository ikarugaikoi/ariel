# waiting

| File | What it is |
|---|---|
| `cases.csv` | the 32 situations: what is waited for, whether something is to be done or only told, and the screen that is nearly it |
| `cases.json` | six of them as they were: what is said (Chinese) and three web pages, `before`, `nearly`, `after` |
| `pages.jpg` | these six as pictures: before, nearly, after |
| `results.jsonl` | one line per situation and run. `look`: whether the quick look saw one picture or two. `wording`: which text the model had been given for the field `until`. `got`: did it say "it has come" to before, nearly, after? Right is `[false, false, true]`. `null`: it did not wait at all; `first_step` says what it did. `until`: what it wrote, for the six |
| `variants.py`, `shared.py` | the wordings, and what the scripts have in common |
| `draw.py` | makes the pictures. Run it first (Google Chrome, invisible) |
| `exam_wait.py` | the main test. `ONE=1`: one picture, as at first |
| `exam_two_pictures.py`, `exam_close_look.py` | other ways to ask, over what `exam_wait.py` wrote. Only their printed sums were kept |
| `exam_look_again.py` | handing back to the model (dropped) |

```bash
cd experiments/watching/waiting
../../../.venv/bin/python draw.py && ../../../.venv/bin/python exam_wait.py used,short
```

They need the model server from [docs/models.md](../../../docs/models.md).

The other 26 pages are not here: they were modelled on the kind of screens one person uses. File and variant names were translated; two pictures of a real screen, used as an extra check, are left out.

`first` is the text of 31 December, 21:30: "what the screen looks like then, what can be seen, e.g. 'the square turns green and says Click!'"
