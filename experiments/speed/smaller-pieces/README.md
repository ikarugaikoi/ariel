# Send only the changed piece (dropped)

[Back to the page](../README.md#7-send-only-the-changed-piece)

- `changes.py`: finds what has changed between two screenshots and makes the pictures for each way.
- `replay.py <way>`: asks every recorded step again. Ways: `whole`, `same`, `piece`, `small960`, `large1280`, `first960+1280`, `edge1280`, `edge1600`.
- `replay-numbered.py`: every picture has a number, and coordinates are meant inside one of them.
- `replays.csv`: one line per way and step: is the answer the same as when it was recorded, or what is different (another tool, another place by more than 15 of 1000, other text); seconds; tokens read anew. With "only the changed piece", the last 13 steps are missing.
- `steps.csv`: how much of the screen had changed at each of the 181 steps, and how long it took when it was recorded.

The recorded steps are from the made-up desktop, in full requests with pictures, and too big to include. Make your own with [`../step-times/record.py`](../step-times/); `whole` has to be replayed first, it is the control. `replay-numbered.py` changes a line of Ariel's instructions as they were on 31 December.
