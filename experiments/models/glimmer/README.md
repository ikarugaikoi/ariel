# Glimmer 1.5 against Qwen4: scripts and data

- `run_both.sh`: all tests, first Qwen4, then Glimmer. The programs are in [old-tools](../old-tools/).
- `look.py`: how long one look at a new picture takes, at three sizes; to be started from Ariel's folder. Every picture is new, otherwise the server answers from its cache and looks much faster than it is. The output was not kept.
- `jobs.csv`: the 48 jobs. `seconds_to_done`: from the sentence until the job is done on the screen; `seconds_until_free`: until Ariel has noticed it. `clicked_and_when`: each control with the second at which it was clicked. A failed job was stopped after 25 s.
- `clicks.csv`: totals of the click tests. Only the misses were written down, as page.target, numbered as in [prompt-length](../prompt-length/).

Both models ran on Splash with `enable_thinking: false`.
