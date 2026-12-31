# "You" means Ariel: files

- `sentences.json`: 90 made-up messages to be passed on, in Chinese. `kind`: `ariel` = "you" is Ariel, `other` = "you" is the one who is written to, `mixed` = both, or a "you" that only calls Ariel. `must` / `mustnot`: patterns by which the answer is judged; `right`: a good answer. Every second sentence, from the first on, is half 0, the others half 1.
- `wordings.py`: the eleven wordings. `answers.jsonl`: what was written with each (`ok` = right). `count.py`: the table, needs nothing but Python.
- `pass-on.py before,rule+reminder7 1`: asks the model again. First `draw-chats.py`, which draws the pictures of the open chats into `pictures/`. `shared.py` puts the earlier wording back into the published version for this. Needs Chrome and the model server ([docs/models.md](../../../docs/models.md)).
- `who-is-meant.py`, `check-afterwards.py`: the two ways with a second question to the model, before and after writing. Their answers were not kept.

In two sentences, and in the answers to them, the name of a place and a few technical words were replaced afterwards; judged again, every answer comes out as before.
