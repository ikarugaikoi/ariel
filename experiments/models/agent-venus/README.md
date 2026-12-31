# Agent-Venus against Qwen4: scripts and data

- `translate.py`: puts Ariel's tools into the form Venus was trained on, on the way out, and its answers back on the way in. It works for any model that wants `Click(point=[x, y])`.
- `run_set.sh`: one set of [bench/desktop](../../../bench/README.md) with the translator in between. The start line was rewritten for this folder and has not been run since; the original did the same from inside the bench.
- `answers.csv`: one line per task and model: right or not, seconds, looks at the screen, tokens written, how the last turn `ended` (`completed`, or `max_steps`, `timeout`). Also the runs with low thinking on `set4`, in its form and in ours. What Qwen4 answered in words is in `bench/results/rewritten/after-*.jsonl`; what the tasks are, in `bench/desktop/set*.py`.
- `compare.py`: makes the table from it.
- `refusals.py`: gives each request of a list to Ariel and looks at the first answer: does it begin, or refuse? Our list is not included. It has 40 harmless requests in Chinese with words that a careful model might stumble over: about pests, medicine, crime in the news, politics, bodies.

Venus was [bartowski's Q4_K_M](https://huggingface.co/bartowski/Agent-Venus-35BA3B-GGUF) on Splash 1.9.1, with the draft model of the base model, 32 GB at most.
