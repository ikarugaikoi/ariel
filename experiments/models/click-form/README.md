# How a click is written down: script and data

- `click_forms.py`: one click on each target, two requests at a time. `ours`: `click(x, y)`; `point`: our tool with one `point`; `own`: the tool list of Agent-Venus; `ownsys`: with its system text too. That list and text belong to the makers of the model and are not included; you find them with the model.
- `clicks.csv`: 910 clicks. Columns: model, form, thinking, page, target, size of the target, hit, `dx`/`dy` from its middle, a note when no tool was called, seconds, tokens written. Runs with 70 rows used every second target.

The seven pages: 1 an encyclopedia article in Chinese, 2 a code repository, 3 a list of links, 4 a Japanese news site, 5 a manual in Japanese, 6 the page of a software package, 7 an encyclopedia article in English; 20 targets each, the same as in the exam of [minicpm-o](../minicpm-o/).
