# The test bench

A made-up Mac desktop (`desktop/apps/desk.html`: Finder, Safari, Mail, LINE, a chat with Claude, calendar, settings…) in an invisible, muted Chrome. Ariel's real program works in it with the real model. Mouse, keyboard, screen and what macOS would say all come from that page; nothing on your Mac is touched, and nothing makes a sound. After each task a check looks at the page: was the right message sent, is the right switch on, was nothing else changed?

```bash
cd bench/desktop
../../.venv/bin/python run.py try1-set4 --set set4 --after     # one set; answers are written to runs/try1-set4
SRC=/path/to/another/ariel/src ../../.venv/bin/python run.py other-set4 --set set4 --after   # another version in the same world
python3 score.py [-v]
```

`--after`: Ariel writes messages and waits for the word, so where the task did not give it, the bench says 发吧 ("send it") at the end. You need Google Chrome and the model server from [docs/models.md](../docs/models.md). Another one: `BRAIN="http://127.0.0.1:8100/v1 name-of-the-model"`. `COMMANDS="turn on the lamp;back up the photos"` gives Ariel a table of commands; none of them is run. While you speak to an Ariel that is running on the same Mac, the bench stands aside (`give_way.py`).

| Set | Tasks | What it is |
|---|---|---|
| `set1` | 168 | everyday jobs in all the apps; **Ariel was improved on these** |
| `set2`, `set3` | 65, 62 | harder ones, the same said differently, long talks, mishaps |
| `set4` | 46 | what one user really said, word for word, mishearings and all |
| `set5`, `set6`, `set7` | 41, 41, 42 | written after a version was finished, and run on it once before anything was changed |
| `set9` | 34 | the caret between two words, and words put in there |

`set0` is the first draft that `set2` builds on. The user and the pages speak Chinese and Japanese.

`results/` holds one line per task: what was said, what Ariel answered, how long it took, whether the check passed. What they mean: [docs/benchmarks.md](../docs/benchmarks.md). The comparison with the original (`results/comparison/`) was made on 29 December with a version of Ariel that is not published. In task `a03` the name of the city, and everywhere some titles, one topic, the time on the clock and what was only playing in the room, were replaced afterwards, in the tasks and in the answers, so an answer may not quite fit.
