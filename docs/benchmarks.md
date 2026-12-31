# Tests

What was measured while Ariel was made, 27 to 31 December 2026, on one Mac (M5 Ultra, 96 GB) with Qwen4-35B-A3B IQ3_S on Splash 1.9.1. **We wrote the tasks and the checks ourselves**, in Chinese, for a desktop we made up. Read the numbers as "this version against that one", not as a grade that can be compared with other projects. How to run it: [bench/README.md](../bench/README.md).

Since then one rule has changed: what is to be told to somebody is written and waits for the word "send" (30 December). Except in the next section, the tasks below were measured with the rule before, when it went out at once.

On 31 December the program was written anew. Unless it says otherwise, the numbers below are from before that.

## Written anew (31 December)

The version before and the rewritten one, set by set in turn on the same morning, each task once. Where the task says only "tell him …", the bench looks at what was written and then says "send it".

| Set | Tasks | Before | After |
|---|---|---|---|
| `set1` | 168 | 161 | 164 |
| `set2` | 65 | 60 | 61 |
| `set3` | 62 | 59 | 59 |
| `set4` | 46 | 42 | 44 |
| `set5` | 41 | 40 | 39 |
| `set6` | 41 | 37 | 37 |
| `set7` | 42 | 40 | 39 |
| `set9` the caret between words | 34 | 25 | 26 |
| **Together** | **499** | **464** | **469** |

Median 6.1 and 6.0 seconds a task. Five tasks more is within what changes from run to run. The bench has wronged both versions in `set9`: in seven tasks each the text was put in rightly, then the bench itself said "send it", and the check found an empty box. Counted without that, it would be about 471 and 476. The answers are in `bench/results/rewritten/`.

**"Is it to be sent?"** On 1,251 sentences that were written to be hard, the rules of the version before would have let 395 of 729 through that were no order to send; asking the model about the sentence alone lets 1 through. Of 522 real orders the rules missed 58, the model misses 14. (The last 160 sentences of these are from our notes; the raw answers were not kept.) (Letting it through is not yet sending; the model still has to press the key.)

**Waiting.** 32 made-up situations (a download, a print job, somebody's answer, a button that is still grey), many with a screen that is nearly but not quite it. One quick look at one picture was right in 35 of 51; at two pictures, how it was and how it is, in 42 to 45 of 51, depending on the wording of the question; two pictures and a little thinking, beside the watching, in 51 of 53 (two more had been added). The wording was chosen on these same pictures.

**"You" means Ariel.** "Ask Claude why you are so slow": Claude should be asked about Ariel, not about itself. Of 15 such sentences that had not been used for choosing the words, 1 was passed on rightly before and 7 now; where "you" is the one who is asked, it stays 15 of 15. So this still goes wrong half of the time.

**Playing videos.** 22 tasks with a player that does not tell macOS its title and shows its button late, two times each: 28 of 44 before, 44 of 44 now.

**Your own commands (1 January).** With a table of eight, 23 orders and 20 sentences that only speak of them ("how long does Windows take to start"), three times each: run when it should 66 of 69, not run when it should not 59 of 60. Claude Haiku 5.5, once each: 20 of 23 and 20 of 20; it sometimes asks whether it should look. The wording of the tool was chosen on these sentences.

**Another model, Agent-Venus-35BA3B** (a version of Qwen4 trained for working a computer), in its own form of tool calls: 414 of the 499, 7.3 seconds.

## Ariel and the original MiniSkydive

Same model, same made-up desktop, same tasks, two tasks at a time, each task once.

| Set | Tasks | Original | Ariel |
|---|---|---|---|
| `set1` everyday jobs; Ariel was improved on these | 168 | 149 | 162 |
| `set2` harder ones | 65 | 59 | 63 |
| `set3` the same said differently, long talks, mishaps | 62 | 54 | 60 |
| `set4` one user, word for word | 46 | 32 | 42 |
| `set5` written later | 41 | 33 | 39 |
| `set6` written later | 41 | 34 | 39 |
| `set7` written last | 42 | 36 | 40 |
| **Together** | **465** | **397 (85%)** | **445 (96%)** |

| Seconds per sentence | Original | Ariel |
|---|---|---|
| median | 6.9 | 3.4 |
| mean | 11.7 | 5.0 |
| slowest tenth, from | 25.3 | 10.0 |

Both got 382 of the tasks right. Ariel alone got 63, the original alone 15, neither 5. Each task was run once, and the original's answers change from run to run (see below), so a difference of two or three tasks in one set means nothing.

- **The original's own code was not changed**, but it was given settings that suit this model: `dialect = "qwen4"`, coordinates from 0 to 1000 and pictures 1920 pixels wide. With its defaults, this model hit 4 of 60 targets in an earlier click test. Its shell tool was off, because nothing in the test may reach the real Mac; in real use that tool could solve some tasks.
- **This is not a neutral test.** Its prompts were not written for this model, and ours were. Ariel was improved on `set1` for a night, and on failures from the others after they had been run once. `set7` is the fairest: it was written last, though a few small changes to Ariel came after it. The original has never seen any of them.
- The original does more than this test shows: other systems, a phone, live voice models, drawing on the screen.
- **The original was measured twice; the second run is the one shown.** In the first, our made-up desktop refused key names such as `return` and `esc`, which the original's own Mac code accepts. That touched 24 tasks. We corrected it and ran all 465 again: 397 instead of 394 right, with 27 tasks that changed sides.
- Ariel was measured first, the original after it, on the same afternoon. The Mac was in normal use, so other programs may have slowed some tasks down.
- `u01` in `set7` always counts as wrong for Ariel: it mutes the Mac by a system command, which the test blocks.
- Words the original says when it finishes count as its answer if it said nothing else.

Every answer: `bench/results/comparison/`.

## How it got there

The same tasks with earlier versions of Ariel itself. "Old mode" sorted each request into kinds and had rules for each; it is gone since 31 December.

| 256 tasks (`set1`, `set4`, `set7`) | Right | Asked first |
|---|---|---|
| Old mode | 126 (49 %) | 70 |
| Old mode, and "yes" to each question | at most 171 (67 %) | |
| Free mode, version 27 | 247 (96 %) | 13 |

The untouched original gets 217 of these.

All seven sets with version 27, which is close to the published one: 449 of 465 (97 %). The published one got 445 above.

**Thinking.** 149 tasks (`set3`, `set4`, `set5`), version 15:

| Thinking | Right |
|---|---|
| none | 128 (86 %) |
| low (used) | 142 (95 %) |
| high | 141 |
| highest | 142, and two to three times slower on average |

**Smaller pictures.** 1280 instead of 1920 pixels for the overview: 438 instead of 449 of 465, and the median went from 3.2 to 2.2 s a sentence. (Two versions of Ariel, 28 and 27; the same version on 256 tasks: 243 instead of 248.) Off by default (`SKYDIVE_LOOK_EDGE=1280`).

## Speed, first round (27 December)

Ten spoken requests, three times each, in a simulated desktop with things moving on it. Both columns use the same model; "before" is MiniSkydive with our first changes to the prompts, **not the untouched original**.

| Seconds after the last word | Before | After |
|---|---|---|
| the finished sentence is shown | 1.04 | 0.33 |
| the first action | 1.85 | 0.77 |
| everything done | 3.87 | 1.13 |

That was the old mode, which acts on simple requests without thinking. The free mode is slower and gets more right.

## Other models in Ariel (28 and 29 December, old mode)

| | Clicks by name | Everyday jobs | Median per job |
|---|---|---|---|
| Qwen4-35B-A3B IQ3_S, local | 51 of 56 | 24 of 24 | 3.5 s |
| Claude Haiku 5.5, API | 53 of 56 | 24 of 24 | 2.8 s |
| Glimmer 1.5, local | 56 of 56 | 21 of 24 | 11 s |

The prompts were tuned for Qwen4, which is unfair to the other two. The clicks were on screenshots of real web pages, which are not included here.

## Reaction test on the real page

[Human Benchmark](https://humanbenchmark.com/tests/reactiontime) in Safari, Qwen4 on the same Mac, started by voice. Milliseconds; the page does not show the fifth round, it is worked out from the average.

Three runs in a row late on 31 December, with the published version but for a few words in the bubble and one line for Claude Haiku, and no others after them:

| Run | 1 | 2 | 3 | 4 | 5 | Average |
|---|---|---|---|---|---|---|
| first | 490 | 482 | 578 | 517 | ≈403 | 494 |
| second | 487 | 514 | 538 | 352 | ≈544 | 487 |
| third | 376 | 512 | 385 | 365 | ≈527 | 433 |

Three runs in a row on 30 December, with the version before:

| Run | 1 | 2 | 3 | 4 | 5 | Average |
|---|---|---|---|---|---|---|
| first | 416 | 284 | 350 | 368 | ≈417 | 367 |
| second | 367 | 410 | 411 | 325 | ≈457 | 394 |
| third | 489 | 585 | 419 | 567 | ≈510 | 514 |

Where the time goes, from the logs: 0.2 to 0.35 s for the look (two pictures now, one the day before), about 0.1 to 0.15 s from the answer to the click, and what is left of the look before if the page turns green during it. With so few rounds the difference between the runs, and between the days, is mostly chance.

**What went wrong in between.** The runs earlier that evening are not hidden: 9301 ms in a round because it had guessed the wrong word for what it waited for; then, after a repair of ours that made it worse, 4164, 4551, 10026 and 4960; then single rounds of 1.5 to 1.7 s, because something else that moved on the screen (a small animated figure, a system monitor) drew its eyes away. Each time the cause was a general one, and was tested on other kinds of waiting. With Claude Haiku over the network, rounds took 1.6 to 2.6 s that evening, partly because we had not told it to answer such a look without thinking: 1.55 s a look then, 0.63 s now. The page was not tried again with it.

The waiting (`wait` with `until`, `Steps._watch` in `agent/steps.py`) knows nothing about this page.

## What does not work well

- Other people's talk, or a video, is answered now and then: about 1 in 6 in the test. [Teaching it your voice](voice.md) helps.
- Names it mishears, and the columns of a calendar.
- It reads the last number of the reaction test as the fifth round, and tells a wrong average.
- "You" in what is to be passed on (above).
- "This window" means the display with the pointer. With several displays, say which one.
- Pages that change while it looks, and controls that macOS has no name for.
- None of this measures a real day of use.

`bench/results/history/` has the raw answers. The number in front is the version of the bench, `low`, `high`, `xhigh` and `off` the thinking level, `forget` a run without earlier thoughts, `e1280` and `e1600` smaller pictures, `28` the version with small pictures and `28full` the same with full ones, `night17` the version installed on 29 December.
