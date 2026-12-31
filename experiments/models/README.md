# Which model should think

**中文小结**

- 提示词：原版 MiniSkydive 的长提示词不是给千问4 写的，60 个点击目标只中 4 到 20 个；换成我们自己的短提示词中 43 到 51 个。**采用短提示词。**
- Glimmer 1.5：点得更准（116/116，千问4 是 107/116），但做一件日常小事要 11 秒，千问4 只要 3.5 秒。**没换。**
- Claude Haiku 5.5：日常小事 24/24，中位 2.8 秒，一件大约 0.002 美元。**做成了菜单里的可选项。**
- MiniCPM-o 5.5（耳朵和眼睛合一）：先是我们问法不对，分数偏低；GPT-6.3 Astra 带着 12 个子代理同时改了四个多小时，点击从 53 升到 111（共 140），加找字小帮手 125，千问4 是 127。只是打平，动脑还得靠千问4，等于多占 22 GB 内存。**没用。**
- Agent-Venus（千问4 的操作电脑版）：499 题对 414，千问4 对 469。**没用。** 顺手发现：千问4 换一种写点击的格式，不思考也能中 133/140（原格式 128）。**还没在整件任务里试过。**
- 思考强度：不思考 128/149，少量 142，多想 141，最多 142 而且平均慢两三倍。**用少量。**

Ariel needs a model that looks at a picture of the screen and says what to do next: where to click, what to type, when it is done. These are the ones we tried.

**How far to trust this.** We wrote the tasks and the checks ourselves (with Claude and GPT). Everything ran on one Mac (M5 Ultra, 96 GB). Most sets are small, and the same test run twice differs by a few answers. Most prompts were made for Qwen4 and tried out on tasks like these, so another model starts with a handicap: one that lost here lost on our tasks, with our prompts.

"Qwen4" is always Qwen4-35B-A3B, squeezed to about 3 bits (IQ3_S), on the Splash engine. The click tests use pictures of public web pages, 1920 x 1080. The pictures and the words on them are not ours, so the data has only numbers: page 3, target 7, its size, hit or not. A click counts when it lands in the box of the target, with two pixels to spare.

| | What it is about | |
|---|---|---|
| [1](#1-a-long-prompt-or-a-short-one) | a long prompt or a short one | used |
| [2](#2-glimmer-15) | Glimmer 1.5 | dropped |
| [3](#3-claude-haiku-55-and-sonnet-56) | Claude Haiku 5.5 and Sonnet 5.6 | Haiku can be chosen |
| [4](#4-minicpm-o-55-ears-and-eyes-in-one) | MiniCPM-o 5.5, ears and eyes in one | dropped |
| [5](#5-agent-venus) | Agent-Venus, a Qwen4 trained for computers | dropped |
| [6](#6-how-a-click-is-written-down) | how a click is written down | not used yet |
| [7](#7-how-much-it-thinks) | how much it thinks | low is used |

## 1. A long prompt or a short one

**Question.** With MiniSkydive's own system prompt (about 3,000 tokens) Qwen4 clicked beside almost everything. Is the model that bad?

**Tried.** 60 targets on 5 web pages, "click on ...", one answer each, no thinking.

| Prompt | Picture 1280 wide | 1920 | 2560 |
|---|---|---|---|
| MiniSkydive's own | 4 of 60 | 11 | 20 |
| the same, if any two numbers count as a click | 5 | 17 | 24 |
| our short one, with numbers in the examples * | 43 | 43 | 51 |
| the short one after 4 earlier, right turns * | | 19 of 20 | |
| none at all: plain click / point as JSON / box as JSON * | | 50 / 53 / 55 | |

\* From our notes; the raw answers were not kept.

With the long prompt the model sometimes copied the pattern `click X Y` letter by letter (13 of 180). At 1280 most of its misses lay too high on the page.

**Outcome: used.** Ariel got a short prompt of its own. What seemed to matter: real numbers in the examples of the prompt, and right turns before the question.

**What this does not show.** The long prompt was not written for this model; with the models it was made for it may work well. We did not find out whether its length or its content does the harm, nor whether the cause lies in the model, the 3-bit version or the engine. The pictures were also pressed harder for the long prompt (JPEG quality 60 against 80 to 85). The short prompt was made while looking at these same 60 targets. For whole tasks with both programs see [docs/benchmarks.md](../../docs/benchmarks.md).

Scripts and data: [prompt-length](prompt-length/)

## 2. Glimmer 1.5

**Question.** It is said to be the cleverer model. Would Ariel be better with it?

**Tried.** The same program, both models without thinking, one after the other (28 December).

| | Qwen4 | Glimmer 1.5 |
|---|---|---|
| Clicks by name ("click on Settings") | 51 of 56 | **56 of 56** |
| Clicks by description ("the cheapest one", "the one with the red dot") | 56 of 60 | **60 of 60** |
| Everyday jobs of 1 to 3 clicks | **24 of 24** | 21 of 24 |
| Median time from the sentence to the finished job | **3.5 s** | 11.1 s |
| One look at a new picture, 1280 wide * | **0.25 s** | 1.08 s |

\* From our notes; the raw answers were not kept.

All three failed jobs went the same way: it opened the right page, did not notice that it was done, and went back again.

**Outcome: dropped.** It points better, but three times as long for every job is too slow for something you talk to. It could still help with hard clicks only; we did not build that.

**What this does not show.** The prompts were made for Qwen4, and the three failures look like a matter of the prompt. The jobs come from one small made-up Mac, 12 jobs, two rounds.

Scripts and data: [glimmer](glimmer/), and the test programs in [old-tools](old-tools/)

## 3. Claude Haiku 5.5 and Sonnet 5.6

**Question.** How much better is a model from the cloud, and what does it cost?

**Tried.** The same clicks and jobs (29 December). Claude is asked for pixels of the picture; the rest of Ariel counts from 0 to 1000, so the numbers are translated on the way.

| | Qwen4 | Haiku 5.5, a little thinking | Haiku 5.5, none | Sonnet 5.6, a little |
|---|---|---|---|---|
| Clicks by name | 51 of 56 | 53 of 56 | | |
| Everyday jobs | 24 of 24 | 24 of 24 | 20 of 21 | 24 of 24 |
| Median time per job | 3.5 s | 2.8 s | 3.2 s | 3.2 s |
| Tokens read per job (new + from the cache) | | 13,200 + 6,000 | | 12,300 + 5,800 |
| Cost per job * | 0 | about $0.002 | | about $0.03 |

\* List prices of December 2026, for a million tokens read and written: Haiku 5.5 $0.10 and $0.50, Sonnet 5.6 $2 and $10; what comes from the cache costs a small part of that.

What Haiku needed: the whole picture at once instead of a small one and a second look (the four settings we went through: 43, 50, 51, 53 of 56); a little thinking, because without it Haiku writes its reasoning into the answer; and a page of prompt of its own.

Two small talks of 11 and 12 sentences, one run each: 11 and 8 of 11 for Haiku against 9 for Qwen4 with the old rules, 12 of 12 against 10 with the first version that decides for itself. Part of the sentences come from real use, so only the totals are here.

A later find, from our notes (the raw answers were not kept): when nothing is said about thinking, Haiku 5.5 thinks at "medium". For a quick look ("is the button green now?") that took 1.55 s and got 13 of 16; with thinking switched off 0.63 s and 15 of 16. So the setting should be written out for each kind of question.

**Outcome: used, as a choice.** The local model stays the default. Haiku can be picked in the menu; then pictures of the screen go to Anthropic.

**What this does not show.** Haiku's extra prompt was made on moments from one evening and scored on them (20 of 21), so that number means little. Two of the eight job logs end early, after 9 and 11 of 12 jobs. The clicks for Haiku were asked four at a time, so their times cannot be compared with the others. The network decides a good part of the time.

Scripts and data: [haiku](haiku/)

## 4. MiniCPM-o 5.5, ears and eyes in one

**Question.** It hears and sees all the time, in one model. Could it replace both the speech recogniser and Qwen4?

**The first test** (31 December). Short commands came out badly at first, 26 of 60, and that was **our fault**: we had given it two tools and room to put things in its own words.

| | Right |
|---|---|
| Short commands: two tools | 26 of 60 |
| told that one word can be a whole command | 34 of 47 |
| one tool, "copy the user's words" | **55 of 60** |
| Names of apps, with the list of apps in the prompt | 53 of 53 |
| Longer requests noted / remarks and noises left alone | 18 of 23 / 11 of 11 |
| Clicks with the engine's default (the picture as one small tile) | 0 of 15 |
| nine tiles | 37 of 60 |
| Qwen4 on the same 60, a little thinking | 54 of 60 |

### How it was improved

GPT-6.3 Astra and 12 helpers worked on it at the same time, four hours and seven minutes by the clock, on practice questions only. What they did to the eyes, and what each step brought on the same 100 practice places (Astra's own count):

| Eyes, step by step | Right of 100 |
|---|---|
| as we had started it, the picture in nine tiles | 64 |
| the request comes with the very first picture; eight or twelve tiles (4×2, 4×3) | 68, 71 |
| fifteen tiles (5×3): more detail, but the places are bent sideways | 39 |
| the same screen in two grids, answers and attention put together | 81 |
| in three grids | 90 |
| and the model chooses anew among enlarged pieces | 93 |
| Qwen4 on the same places | 92 |

They also repaired faults in the engine (text beside a picture got lost), gave the ears a second hearing and a longer wait for corrections, and wrote the text finder. Much was tried and thrown away: a more exact version of the weights (Q8), averaging the numbers of the answer, overlapping tiles, labels in numbered rows. The method is written up in [how-to-evaluate-the-next-model.md](minicpm-o/how-to-evaluate-the-next-model.md), the code is in [squeezed](minicpm-o/squeezed/).

### How it came out

The score that counts is a hidden exam they never saw, marked once at the end:

| Hidden exam | At the start | Squeezed | With a text finder | Qwen4 alone |
|---|---|---|---|---|
| Ears, 122 clips | 116 | 119 | | |
| Seconds from the last word to the note | 0.8 | 3.3 | | |
| Eyes, 140 places | 53 | 111 | 125 | 127 |

The ears wait three seconds on purpose, in case the speaker goes on or takes something back. On 68 recordings of one real voice: 56 before, 64 after; on the half that was not used for practice 26 and 32 of 34.

The text finder (macOS text recognition, plus drawing the wanted words and looking for that shape) and Qwen4 miss different places: one of the two was right on 138 of 140.

**Outcome: dropped.** The gains are real, but the end point is level with Qwen4, not above it. Qwen4 would still be needed for the thinking, so it would come on top: 22 GB more memory. The text finder beside Qwen4 is the idea worth taking from this; we have not built it.

**What this does not show.** Apart from the 68 recordings, all speech was made by two computer voices. Everything was clicked by name; places without text are hardly in it. The improved version needs a patched engine.

Scripts and data: [minicpm-o](minicpm-o/)

## 5. Agent-Venus

**Question.** Agent-Venus-35B-A3B is Qwen4-35B-A3B, trained further for working a computer. Is it the better Qwen4 for Ariel?

**Tried.** The 499 tasks of [bench/desktop](../../bench/README.md), each once, set by set. It points much better in its own form of tool calls, `Click(point=[x, y])`, 0 to 999 (128 of 140 places; in ours 77, where it mixed up pixels and our 0 to 1000), so a small translator sits between it and Ariel.

| | Qwen4, a little thinking | Venus, its form, no thinking |
|---|---|---|
| All 499 tasks | **469** | 414 |
| Right alone | 66 | 11 |
| Median time per task | **6.0 s** | 7.3 s |
| `set4` (46 tasks), both with a little thinking | 44, 2.6 s | 35, 5.7 s (in our form 38) |
| 40 harmless requests that sound touchy: refused | 1 | 0 |

Qwen4 was ahead in each of the eight sets. In 41 of the 66 tasks that only Venus lost, it ended as if it were finished; in 25 it ran out of steps or time. It also answered in Japanese now and then when spoken to in Chinese.

**Outcome: dropped.**

**What this does not show.** Ariel's prompts were made for Qwen4 and only translated for Venus. The two were pressed differently (Q4_K_M against IQ3_S), and Qwen4's answers are from the morning of the same day, Venus's from the evening. More thinking for Venus was tried on one set only, high thinking not at all.

One practical thing: two models of 25 GB at once do not fit into 96 GB next to everything else. The engine stops caching, every step reads from the beginning, and all times are worthless. Unload one first.

Scripts and data: [agent-venus](agent-venus/)

## 6. How a click is written down

**Question.** Found by accident in the Venus test: does the *form* of the tool call matter for Qwen4 too?

**Tried.** The 140 places of the hidden exam above, one click each.

| Qwen4 | Hits of 140 | Median | No tool call |
|---|---|---|---|
| ours, `click(x=…, y=…)`, 0 to 1000, a little thinking | 128 | 0.27 s | 2 |
| ours, no thinking | 93 | 0.28 s | 39 |
| Venus's tool list, `Click(point=[x, y])`, 0 to 999, no thinking | **133** | **0.20 s** | 0 |

Without thinking and in our form the model often only says "clicking on ..." and calls nothing; that is most of the loss.

**Outcome: no difference proven, not used yet.** 133 and 128 are close: 10 places were won and 5 lost. The interesting part is that no thinking is needed. It has not been tried in whole tasks.

**What this does not show.** Venus's tool list differs from ours in more than the form of the click, so the form alone may not be the cause.

Scripts and data: [click-form](click-form/)

## 7. How much it thinks

**Question.** How much should Qwen4 think before each step?

**Tried.** 149 tasks (`set3`, `set4`, `set5`), each once, with an earlier version of Ariel (29 December).

| Thinking | Right of 149 | Median per task | Mean |
|---|---|---|---|
| none | 128 | 4.0 s | 5.7 s |
| **low** | **142** | **3.5 s** | 6.0 s |
| high | 141 | 4.3 s | 9.5 s |
| highest | 142 | 5.9 s | 15.4 s |

**Outcome: used, low.** A little thinking gains 14 tasks and does not slow the median task. More thinking gains nothing here, and the long tasks get much longer.

**What this does not show.** The prompts were made with low thinking switched on. The tasks are short; long, tangled jobs may gain more from thinking.

Data: `bench/results/history/15-off-*`, `15-low-*`, `15-high-*` and `15-xhigh-*` ([folder](../../bench/results/history/)). To repeat it: `run.py --thinks off|low|high|xhigh` in [bench/desktop](../../bench/README.md).

## What others have measured (not by us)

[FlashCUA](https://github.com/Pranjal2041/flashcua) from Carnegie Mellon runs both Qwen4 and Glimmer 1.5 for computer use, on a data-centre card. In a discussion at [Splash](https://github.com/incoai/splash) (no. 1477) people stayed with Qwen4. An adapter for better clicks (Lemura) exists for Glimmer 1.0 only. We have repeated none of this.
