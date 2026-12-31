# Look again only at what has changed (dropped)

[Back to the page](../README.md#5-look-again-only-at-what-has-changed)

**The patch is a dropped experiment: the model reads old text with it.** It is here so that nobody has to write it again to find that out. Splash is made by [incoai](https://github.com/incoai/splash) and is under the Apache License 2.0; they have nothing to do with this change.

- `splash-1.9.1-changed-cells.patch`: against the commit "Prepare Splash 1.9.1 …" (`4250b86`). `splash-1.9.1-margin.patch` goes on top and adds cells around the changed ones.
- `start-server.sh`: the patched server on a port of its own. `setting.txt`, written by the scripts, is read again for every picture.
- `changed-text.py`, `changed-text.txt`: a few characters have just changed; what do they say? **The test that decided it.**
- `clicks-after-change.py`, `clicks.csv`: first a page with a hole, then the whole page: where to click? `holes` A and B are two layouts of the holes, only comparable within themselves. "Seen alone": an earlier version, in which the changed cells did not see the rest of the picture. That code was not kept.
- `tasks.sh`, `tasks.csv`: whole jobs on the made-up desktop. Six tasks of `set9` in which the server had not answered were done again.
- `picture-times.csv`: every new picture in the server's log: how many of its 2,040 cells had changed, how long it took to read (this includes the language model's part).
- `blank-cells.py`: how much of a screenshot is of one colour.

The clicks need your own pages (`SHOTS=<folder>`, see the head of the script); ours were public web pages and are not included. The pages are only numbers here.
