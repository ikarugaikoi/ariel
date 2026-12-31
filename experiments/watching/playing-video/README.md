# playing-video

| File | What it is |
|---|---|
| `video_tasks.py` | the 22 tasks (Chinese) with their checks. `va` to `vs` came first, `vt` to `vx` after a review |
| `prepare.py` | makes a copy of [bench/desktop](../../../bench/desktop) in which the video has no title, the play button changes its look 2.5 s late, and macOS can be late too |
| `results.jsonl` | one line per task and time: right or not, seconds, number of steps, what was answered. A title in three answers was replaced by 那个视频 ("that video") |

| `run` | Tasks | What it was |
|---|---|---|
| `before`, `after` | 22 × 2 | the comparison that counts |
| `before-18` | 18 × 2 | the version before, with the first 18 tasks |
| `told-playing-now` | 18 × 3 | after a click it is told "macOS says: it is playing now. Trust this; the play button in the picture is late" |
| `told-this-press-worked` | 18 × 2 | it is told "This press worked: macOS says the video has begun to play. The button in the picture is late, do not press again because it has not changed" |
| `may-ask`, `may-not-ask` | 54 each, on 11 of the tasks | may the play tool also be used to ask whether it plays? `changed_the_volume`: it did so without being asked |
| `released` | 22 × 3, one of them twice | the last run before it was installed |

```bash
.venv/bin/python experiments/watching/playing-video/prepare.py /tmp/video-desk
cd /tmp/video-desk && TIMED=1 LIMIT=40 <repository>/.venv/bin/python run.py try1 --set video_tasks --after --times 2
```

Google Chrome and the model server from [docs/models.md](../../../docs/models.md) are needed. The version from before the repair is not in this repository. The wording in use now is a third one: it states only the fact (`news` in `src/skydive_agent/actions/media.py`).
