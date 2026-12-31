# Keep the conversation open

[Back to the page](../README.md#3-keep-the-conversation-open)

- `live_look.py`: how it was done. One conversation, each look adds only the new picture (960 pixels wide), the oldest looks are dropped during a wait.
- `game.py`: the reaction test on a made-up page, played by the real program with the real model.
- `trace.py`: the same with a clock on every stage between the screen changing and the click.
- `rounds.csv`: one line per round, in milliseconds after the page turned green: picture arrived, model asked, first word, answer, click; and how many tokens the server had to read anew. "open, after merging" is the same thing after it was put together with other changes of that day.

The scripts were written for the program of that time, which is not published: they are here to be read, not to be run.
