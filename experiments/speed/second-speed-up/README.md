# A shorter way for harmless requests

[Back to the page](../README.md#10-a-shorter-way-for-harmless-requests)

- `work.py [seed]`: 12 jobs in made-up settings and news pages, or 8 in a music player (`SET=2`), done by the real program with the real model. The pages answer after 0.08 to 0.7 s, one in ten after 1.3 to 2 s.
- `jobs.csv`: one line per job. `totals.txt`: the last line of each run, with the looks and the pauses to think.
- `switch_risk.py`, `switch-risk.txt`: does a click land on another page because the user looked at it for a moment? No model is asked; a fixed rule plays it.
- `reaction-game.csv`: the game of [`../open-conversation/`](../open-conversation/) with both versions, milliseconds of five rounds each.

"Before" is the version of the morning of 28 December, "after" the last one that was measured in full; a few safety fixes came before it was put in use the same day. The scripts were written for the program of that time, which is gone and not published: they are here to be read, not to be run.
