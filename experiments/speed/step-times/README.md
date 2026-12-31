# Where the time of a step goes

[Back to the page](../README.md#where-the-time-of-a-step-goes-now)

- `record.py <name> <arguments of bench/desktop/run.py>`: does the made-up jobs and writes down every request to the model with its answer and its times.
- `split.py <name>`: reading, thinking and writing, from what `record.py` wrote.
- `requests.csv`: 483 requests. `step` = a step of a job; `reading ahead` = the model reads the screen before the words are complete; the rest are second looks at an enlarged piece and short questions. Seconds from the question to the first word, to the end of the thinking, to the end; tokens; the tools it called.
- `steps.csv`: 1,548 steps from all jobs of seven sets, from Ariel's own log: seconds for the model, for doing it, and for waiting until the screen is at rest.

Both work with the present program; start the model server first (see [docs/models.md](../../../docs/models.md)).
