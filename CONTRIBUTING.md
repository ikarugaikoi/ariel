# Contributing

Issues and pull requests are welcome, in English or Chinese. This is a small project by one person, so answers may take a while.

- Something about MiniSkydive itself, or its Windows, Linux and Android versions? Please go to [the original](https://github.com/MiG-NJU/MiniSkydive).
- Keep a change to one thing, and say how you tested it: `uv pip install --python .venv/bin/python -e ".[dev]"` (or the same with pip) and `.venv/bin/python -m pytest -q`, `swift test --package-path app`, or `bench/desktop`.
- Prefer a general cause over a rule for one sentence. A change to the prompts should win on `bench/desktop` as a whole, not on the one task it was made for.
- **Look before you attach a log or a screenshot.** `brain.log`, `runs/` and `history.txt` contain what you said and what was on your screen.
- Never commit `voice/me.json`, recordings, `my_words.json`, `my_commands.txt`, `.env.local` or keys.

By contributing you agree that your work is licensed under Apache-2.0.
