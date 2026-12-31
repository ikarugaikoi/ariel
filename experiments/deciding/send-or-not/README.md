# Send or not: files

- `sentences.jsonl`: 1,251 made-up sentences in Chinese, Japanese and English, one per line. `order`: true = an order to send now. `set`: `1a` (the second rules were written on these), `1b`, `2`, `3` (each written after the version before had been measured). The other fields are the answers, true = "taken for an order": `rules1`, `rules2`, the wordings `A` to `H`, `+` = with a little thinking first, `final` = the version that is used (wording F, a little thinking, sentences without any word of sending not asked at all).
- `score.py`: counts them, set by set. Needs nothing but Python.
- `wordings.py`: the eight wordings of the question, word for word.
- `ask.py C,F,F+ 3`: asks the local model again. Needs the model server ([docs/models.md](../../../docs/models.md)).
- `second-rules.py`: the second set of rules, never installed. The first ones are not published. The answers of both were worked out again for this folder and need no model.

Not every wording was put to every set, or the answers were not kept; then the field is missing. The answers of the final version on set 3 were not kept either: our notes say 0 of 85 let through and 2 of 75 missed.

In five sentences a detail was replaced afterwards. The model had not been wrong about any of them, and both sets of rules say the same to the old and the new sentence.
