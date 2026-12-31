# word-list

| File | What it is |
|---|---|
| `app-names.csv` | 53 names of apps, three synthetic voices: right before and after seven names were added to the list. Only well known names are spelt out |
| `commands.csv` | 60 short commands for macOS, three voices |
| `near-words.csv` | sentences with words that sound like the ones in the list, two voices, afterwards only |
| `position.csv` | how often four names were heard rightly when A and B stand at different places of the list. A is written as one word but sounds like two ordinary English ones, B sounds like the name of a god, C is another one from the list |
| `items.py` | what is said, and what the text must contain |
| `make_clips.py` | makes the clips with macOS's voices, **one at a time** (see below) |
| `hear.py` | runs both recognisers over them: `WORDS=list.json ../../../.venv/bin/python hear.py after.json 2,3` |
| `position.py` | one name at every place of a list |

**Do not make many clips at once.** We ran hundreds of `say` processes, four to eight at a time. macOS's audio service went to 100 % and then hung, with an audio tool installed that attaches itself to every program with sound. Reading finished files into a model touches no audio.

`position.py` is a shorter version of four scripts of ours; `hear.py` was fitted to the present program. Neither has been run again since. The list itself is private; [my_words.example.json](../../../my_words.example.json) shows its form.
