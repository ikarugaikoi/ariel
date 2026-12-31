# Claude as the brain: scripts and data

- `run_jobs.sh`: the everyday jobs with Claude; [work.py](../../speed/second-speed-up/work.py) does the work. How a request is put into Claude's form (pixels, thinking, the extra prompt) is in the Ariel of today: `src/skydive_agent/llm/claude.py`.
- `jobs.csv`: 92 jobs, columns as in [glimmer](../glimmer/). "Last wording" is the prompt after the last change. The logs of two runs end early: `no thinking`, seed 1, after 9 jobs, and `last wording`, seed 3, after 11.
- `requests.csv`: every request of these runs with seconds and tokens. `input_tokens` is all that was read, `cached_tokens` the part of it that came from the cache and costs much less. This includes the requests of the jobs that are missing in `jobs.csv`.
- `clicks.csv`: clicks by name for the four settings we went through. The first two used a smaller picture first, the second of them with another look at the whole picture; the third the whole picture at once. This is our reading of the logs; the settings were not written down at the time.

Not included: the test of moments from real use, because its pictures show a real desktop, and the talks, because part of their sentences was really said.
