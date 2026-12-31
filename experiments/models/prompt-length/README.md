# A long prompt or a short one: scripts and data

- `collect_targets.py`: takes pictures of web pages (Playwright, Chrome) and finds up to 12 clickable texts on each. Our five pages: 1 a code repository, 2 an encyclopedia article in Chinese, 3 a Japanese portal, 4 a list of links in small print, 5 a page of a manual. Pictures and words are not included, they are not ours; pages change, so yours will differ anyway.
- `stock_prompt.py`: MiniSkydive's own prompt, taken from [its source](https://github.com/MiG-NJU/MiniSkydive) (`src/skydive_agent/agent/prompts.py`).
- `three_ways_to_ask.py`, `short_prompt.py`: no prompt, and our first short one. `prompt_or_length.py`: filler text of the same length instead of the real prompt; we have no result of it any more.
- `stock-prompt.csv`: the 180 answers with the stock prompt.

`LLM_API` and `LLM_KEY` are the address and key of a server with the OpenAI chat interface; the name of the model stands in each script (`M=`).

Columns: width of the picture, page and target, size of the target in pixels, `form` of the answer (`click X Y`, other brackets, the pattern copied, no click), `hit` (only `click X Y` counts), `hit_any_form` (any two numbers count), `dx` and `dy` from the middle of the target, seconds, tokens. The seconds are with the picture mostly in the cache.
