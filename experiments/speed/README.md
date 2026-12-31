# Speed: what made it faster, and what did not

**中文小结**
- **有用：** 听写、看屏幕、想，跟“等你说完”同时进行，第一个动作 1.85 → 0.77 秒；边听边想，2.16 → 1.18 秒，对错不变；任务中一直开着同一段对话、只加新图，反应游戏一轮 614 → 340 毫秒；给内存设上限（57 → 32 GB），不变慢。
- **能快但会错多一点：** 整屏图从 1920 缩到 1280，每句 3.2 → 2.2 秒，465 题少对 11 题。默认不开。
- **放弃：** 改 Splash 只重看屏幕上变了的格子，每张图 0.64 → 0.31 秒，但会把旧字当新字（40 题对 31，整张看 40）；只给模型变了的那一块，或大图配小图，181 步里答案不变的从 157 掉到 126–135（只给那一块、不给别的：168 步里 144 → 116）；放大再看时让它写短一点，312 题从对 292 掉到 281 和 275。
- **没差别：** 每秒看屏幕 60、30、15 次一样快，只有 8 次慢一点。
- **在旧的“规则模式”里有用，随它一起去掉了：** 明显无害的话走近路，办完一件事 5.8 → 3.8 秒，40 题全对（原来 37）。
- **现在一步 1.4 秒左右：** 模型 0.87（大半在读新截图），动手 0.25，等屏幕 0.31。

Everything here was measured on one Mac (M5 Ultra, 96 GB) between 27 and 31 December 2026, with Qwen4-35B-A3B IQ3_S on Splash 1.9.1. We wrote the tasks and the checks ourselves, with Claude and GPT. Most sets are small, and answers change a little from run to run: a difference of two or three tasks means nothing. Times are medians unless it says otherwise. [`scores.py`](scores.py) works out the tables again from the files in the folders. The scripts are ours as we used them; paths, names and comments were changed for this page, and we have not run them against a model again since.

"Rule mode" is an early version of Ariel that worked by fixed rules; it is gone. MiniSkydive has nothing of the kind.

| | Attempt | Outcome |
|---|---|---|
| 1 | [Listen, look and plan at the same time](#1-listen-look-and-plan-at-the-same-time) | used |
| 2 | [Smaller pictures](#2-smaller-pictures) | an option, off; small pieces for the second look: used |
| 3 | [Keep the conversation open](#3-keep-the-conversation-open) | used |
| 4 | [Think while the user is still speaking](#4-think-while-the-user-is-still-speaking) | used |
| 5 | [Look again only at what has changed](#5-look-again-only-at-what-has-changed) | dropped |
| 6 | [A shorter answer for the second look](#6-a-shorter-answer-for-the-second-look) | dropped |
| 7 | [Send only the changed piece](#7-send-only-the-changed-piece) | dropped |
| 8 | [Limits for the memory](#8-limits-for-the-memory) | used |
| 9 | [How many looks a second](#9-how-many-looks-a-second) | no difference |
| 10 | [A shorter way for harmless requests](#10-a-shorter-way-for-harmless-requests) | used, then gone with the rule mode |
| | [Where the time of a step goes now](#where-the-time-of-a-step-goes-now) | |

## 1. Listen, look and plan at the same time

**Question.** After the last word, Ariel waited to see whether more was coming, then wrote the words down, then looked, then thought. Can all this happen during the wait?

**Tried.** Recognise the last words during the silence and check them once it is long enough; send the picture before the words, so that the model reads it while the user speaks; plan the first step meanwhile; wait shorter or longer depending on whether the sentence sounds finished; check only the place that is clicked, not the whole screen. Ten spoken requests, three times each. Seconds after the last word:

| Made-up desk | Version | Right | Sentence shown | First action | All done |
|---|---|---|---|---|---|
| motionless | before | 24 of 24 | 1.06 | 1.85 | 4.01 |
| motionless | first build | 24 of 24 | 0.38 | 0.82 | 1.28 |
| **moving** | first build | **0 of 10** | 0.41 | never | |
| moving | before | 30 of 30 | 1.04 | 1.85 | 3.87 |
| moving | second build | 30 of 30 | 0.33 | 0.77 | 1.13 |

The first live words came after 0.20 instead of 0.61 s. (Medians of each request, then their mean. The motionless desk had only eight of the ten requests at first.)

**The lesson.** On a desk where nothing moved, the first build was perfect. On the first moving one, with a clock and a small figure, it stopped every single action: it compared the whole screen before each click. From our notes: of 27 pairs of real screenshots, all 27 counted as "changed". Test on something that moves.

**What we took from it: used.** The rule mode it was built for is gone; the wait that depends on the sentence (`src/skydive_agent/endpoint.py`) and the overlapping stayed, the latter as attempt 4.

**Not shown.** Synthetic voices, ten simple requests. "Before" is MiniSkydive with our first changes, not the original.

Scripts and data: [first-round](first-round/)

## 2. Smaller pictures

**Question.** Reading the new screenshot is the slowest part of a step. How small may it be?

| Width | First word, new picture | Whole sentence | Right |
|---|---|---|---|
| 960 | 0.13 s | | |
| 1280 | 0.21 s | 2.1 s | 243 of 256 |
| 1920 | 0.62 s | 3.2 s | 248 of 256 |

Same version, same tasks (sets 1, 4 and 7). Over all seven sets, 1280 got 438 of 465; the version just before it, with 1920, got 449 (2.2 against 3.2 s a sentence). 1600 pixels: 97 of 104 at 2.7 s, against 102 at 3.2 s, so nothing in between either.

**Clicking** suffers more than whole tasks: 57 of 60 targets at 1920 and 45 at 1280 (from our notes; the raw answers were not kept), whatever the size of the pictures before. But a *second look* need not see the whole screen. "Where exactly is it?", for 56 targets on web pages:

| Second look at | Hit | Seconds |
|---|---|---|
| the whole at 1920 | 47 | 0.78 |
| the whole at 1280 | 41 | 0.30 |
| a piece of 960×540 in full size, around where it was found at 1280 | **51** | 0.31 |

**What we took from it.** The small piece for the second look: **used**. 1280 for the overview: an option, off by default (`SKYDIVE_LOOK_EDGE=1280`).

**Not shown.** Other models. With a long prompt that had not been written for this model, it hit 4, 11 and 20 of 60 at 1280, 1920 and 2560 pixels: the prompt mattered more than the size. A server that has seen a picture before answers much faster, so every picture has to be a new one.

Scripts and data: [picture-size](picture-size/)

## 3. Keep the conversation open

**Question.** In a reaction game, every look read 1,200 to 3,200 tokens again for a picture of 540. Can the conversation stay open, with only the new picture added? The idea is from [SkydiveLight](https://github.com/skydivelight/SkydiveLight), which feeds new pictures into a running request.

**Tried.** The model with the real program and a made-up copy of a reaction test, old and new in turn, 18 rounds each. Milliseconds after the page turned green:

| | Request sent | First word | Click | Tokens read anew |
|---|---|---|---|---|
| before | 54 | 533 | **614** (445–699) | 2,480 |
| open conversation | 16 | 252 | **340** (247–371) | 544 |

No click came too early. The first number is smaller because a new picture was now sent on at once.

**What we took from it: used.** For ordinary jobs our first try at this went wrong: with old screenshots in the conversation, the model clicked on things of the page before. The later free mode keeps the conversation open during a task, with every step's report in it, and that works.

**Not shown.** A real page and a real browser add about 0.1 s; see [docs/benchmarks.md](../../docs/benchmarks.md).

Scripts and data: [open-conversation](open-conversation/)

## 4. Think while the user is still speaking

**Question.** By our notes, the first action came 3.0 s after the last word in real use: 1.1 s of waiting whether more was coming, 1.4 of thinking, 0.5 of doing. Can Ariel think during the wait, and throw the thought away if more comes?

**Tried.** When speech begins, the model reads the screen. At each pause it thinks about the words so far. Nothing is done before the sentence is over; then the words, window, text field and picture must still be the same, or it thinks again. Our made-up desktop, sentences timed as if they were spoken:

| | Right, before | Right, thinking ahead | First action | All done |
|---|---|---|---|---|
| one test at a time (26 tasks) | 26 | 25 | 2.16 → **1.18 s** (25 of 25 faster) | 5.29 → 3.43 s |
| four at once on one GPU (331 tasks) | 303 | 302 | 2.79 → 1.96 s | 5.62 → 5.17 s |

In 302 of 350 sentences with an action, the last thought had been about the very words that were finally said.

**What we took from it: used** (`think_ahead` in `config.toml`). Only with a local model; an API would be sent, and paid for, every half sentence.

**Not shown.** Real voices: here the words were given, not heard. With four tests at once, 53 of 350 first actions came more than 0.3 s later than before.

Scripts and data: [think-ahead](think-ahead/)

## 5. Look again only at what has changed

**Question.** After a step, only part of the screen is new: 3 % in the middle on our made-up desktop, 25 % on real screenshots (from our notes). Can the vision part of the model look at those cells alone and keep the rest from the last picture?

**Tried.** We changed Splash 1.9.1 (by [incoai](https://github.com/incoai/splash), Apache-2.0): the keys and values of the last picture stay in memory (about 1 GB), and only the 32×32 cells that differ are computed anew. The model still gets a whole picture.

| | Whole picture | Changed cells |
|---|---|---|
| reading a new picture, during tasks | 0.64 s | **0.31 s** |
| clicks after a change, 86 targets | 74 | 77 |
| six sets of whole tasks, once | 260 of 290 | 265 of 290 |
| the set with the most steps, three times | 116 of 123 | **109 of 123**, 21 % more steps |
| **a few characters have just changed: what do they say?** | **40 of 40** | **31 of 40**, 7 times the old text |

With one more cell around each change, or three to the left and right, it was 37 of 40, still with old numbers. One shopping task failed three times out of three: the basket said 1, the model read 0. What was there before seems to live on in the kept values of the whole picture.

**What we took from it: dropped.** Clicking did not show the fault at all; only reading did. Whoever tries this should ask about text that has just changed first. Skipping cells of one colour would be safe, but by our notes only a third of a real screenshot is, which saves 0.1 s at most: not done.

**Not shown.** Other vision models. The 40 and the 31 in the last row are from our notes; that output was not kept.

Patch, scripts and data: [changed-cells](changed-cells/). **The patch is a dropped experiment. Do not use it as it is.**

## 6. A shorter answer for the second look

**Question.** For the second look, the model writes 46 tokens of JSON for one box. Would 20 do?

| Asked for | Right of 312 | Tokens |
|---|---|---|
| (first guess, no second look) | 278 | |
| JSON with `bbox_2d`, as it is | **292** | 46 |
| only the four numbers | 281 | 20 |
| a short list | 275 | 20 |

**What we took from it: dropped.** It would save about 0.1 s and lose 11 to 17 targets. The long form is most likely the one the model was trained with.

**Not shown.** Exact times; the GPU had other work during this test. The targets are on real web pages, which are not included.

Script and result: [short-second-look](short-second-look/)

## 7. Send only the changed piece

**Question.** The same idea as 5 without touching the engine: send the changed piece of the screenshot alone, or with a small overview.

**Tried.** 181 steps recorded on our made-up desktop were asked again, each with the picture given in another way. How often is the answer the same as before? The unchanged question gives the same answer only 157 times, so that is the most one can expect.

| Picture | Same answer | Mean seconds |
|---|---|---|
| whole, 1920 (control) | 157 of 181 | 0.74 |
| none if nothing has changed, else whole | 153 | (see below) |
| whole, 1600 | 145 | 0.58 |
| whole, 1280 | 136 | 0.42 |
| overview of 960 and the piece, three orders | 129, 130, 135 | 0.43–0.52 |
| pieces with numbers, coordinates inside the piece | 126, 130 | 0.44–0.49 |
| only the piece, told where it belongs | 116 of 168 (control 144) | 0.38 |

What went wrong most often was the place: it gave coordinates within the small picture, although it had been told to use the whole screen.

**What we took from it: dropped**, all of them. Sending nothing when nothing has changed does little harm, but only 19 of the 181 steps are like that.

**Not shown.** Another answer is not always a wrong one. The times of the first two rows are too good, because the server knew those pictures already; when they were recorded, these steps took 0.83 s.

Scripts and data: [smaller-pieces](smaller-pieces/)

## 8. Limits for the memory

**The big model.** Splash keeps old conversations in memory and fills whatever it is allowed: 57 GB after some days. With `--max-memory` at 32 GiB instead of 57.7:

| First word | 57.7 GiB | 32 GiB |
|---|---|---|
| a conversation of 30 steps, up to 70,000 tokens | 0.38 s | 0.35 s |
| two conversations at once | 0.58 s | 0.55 s |
| 142,000 new tokens | 18.0 s | 17.9 s |
| tasks right (sets 4, 5, 6) | 120 of 128 | 121 of 128 |

One request of 978,000 tokens took 152 s, and the model found both numbers hidden in it. The memory stood at 32 GB.

**The speech model.** Our own fault: MLX keeps every freed buffer, and recordings all differ in length, so the speech program grew to 13 GB in an hour. From our notes (153 recordings of noise; the raw output was not kept): no limit 18 GB and 25 ms a recording; 2 GB 4.9 GB and 23 ms; 1 GB 30 ms; 0.5 GB 40 ms.

**What we took from it: used**, both. The limit for speech is one line in `src/skydive_agent/audio/qwen_worker.py`; the one for Splash is yours to set.

**Not shown.** How low it can go. With 32 GiB the engine still plans for a context of a million tokens, and Ariel never uses more than 200,000 (then it forgets the older half), so there should be room for a lower limit; we have not tried one. Macs with less memory; whether 32 GiB is enough for several programs that all use the model.

Scripts and data: [memory-caps](memory-caps/)

## 9. How many looks a second

**Question.** Does Ariel notice a change sooner if macOS delivers 60 pictures a second instead of 8?

From our notes; the raw output was not kept: 60, 30 and 15 a second noticed a change after 40 to 50 ms and used the same power (2 % of one core at rest, 10 % with things moving). 8 a second needed 92 ms and saved about 1 %. macOS only delivers a picture when something has changed.

What did matter was how the pictures were thinned out. Before, one that came within 0.22 s of the last was thrown away, so a quick second change was seen after 199 ms, once after 818. Now the newest is always kept: about 60 ms.

**What we took from it: no difference**, except at 8. It is 60, and can be changed in the menu.

Scripts: [looks-per-second](looks-per-second/)

## 10. A shorter way for harmless requests

**Question.** In the rule mode, a click was followed by a look after 0.1 s, before the page had answered. So Ariel clicked again, was stopped because "the screen had changed", took the two clicks for an endless loop and stopped to think.

**Tried.** For requests that only open, click, look or scroll: wait until the page has answered and come to rest, look again if it changes meanwhile, never click the same thing twice before it has answered, locate on a small piece, and send one short text instead of all old steps. 20 jobs on made-up settings, news and music pages, two times each with other seeds:

| | Before | After |
|---|---|---|
| right | 37 of 40 | **40 of 40** |
| job finished | 5.8 s | **3.8 s** |
| Ariel free again | 8.2 s | 5.1 s |
| clicks (78 needed) | 105 | 95 |
| pauses to think | 77 | 47 |
| reaction game, 25 rounds | 313 ms | 309 ms |

**The risk.** Two pages that look alike, and the user looks at the other one for a moment: does the click land there? 87 of 320 times before. The first faster version made it *worse*, 107. The one we used asks when the user has clicked in between: 9 of 320 (from our notes).

**What we took from it: used**, and gone since 31 December with the rule mode. Waiting for the page to come to rest is still there.

**Not shown.** The jobs were written by us while we made this version. If the page changes without a click of the user, the check does not help.

Scripts and data: [second-speed-up](second-speed-up/)

## Where the time of a step goes now

991 steps after the first one, on the made-up desktop (31 December, the rewritten version). Mean seconds:

| | Seconds |
|---|---|
| The model | **0.87** |
| of it, when there is a new screenshot: reading it | 0.69 |
| thinking | 0.10 |
| writing | 0.06 |
| Doing it (half of the steps take under 0.11 s; typing takes longer) | **0.25** |
| Waiting until the screen has answered and is at rest | **0.31** |
| **Together** | **1.43** |

The three lines of the model are from 191 other steps on the same desktop. Of the 0.69 s, by our notes, about half is the vision part turning the picture into tokens. The first step of a request takes the model only 0.30 s, because it has thought ahead.

So three fifths of a step are the model, and most of that is one new picture. Attempts 2, 5 and 7 went for that picture, and each of them cost right answers. What is left on our side is the waiting.

Scripts and data: [step-times](step-times/)
